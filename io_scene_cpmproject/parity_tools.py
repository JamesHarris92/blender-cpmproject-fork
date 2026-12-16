"""CPM 0.6.28 parity operations: roots, generators, templates, UV and exports."""
import bpy, json, math, os, base64, struct
from bpy.types import Operator
from bpy.props import EnumProperty, StringProperty
from . import import_cpmproject
from .generator_common import _base_data, _new_cube, _next_store_id

ROOTS = (
 ('cape','Cape',''), ('elytra_left','Elytra Left',''), ('elytra_right','Elytra Right',''),
 ('armor_helmet','Armor Helmet',''), ('armor_body','Armor Body',''),
 ('armor_left_arm','Armor Left Arm',''), ('armor_right_arm','Armor Right Arm',''),
 ('armor_leggings_body','Armor Leggings Body',''), ('armor_left_leg','Armor Left Leg',''),
 ('armor_right_leg','Armor Right Leg',''), ('armor_left_foot','Armor Left Foot',''),
 ('armor_right_foot','Armor Right Foot',''))


def _varint(value):
    value=int(value); out=bytearray()
    while value & ~0x7f:
        out.append((value & 0x7f)|0x80); value >>= 7
    out.append(value); return bytes(out)

def _svarint(value):
    value=int(value); sign=0x40 if value<0 else 0; value=abs(value)
    out=bytearray(); b=(value&0x3f)|sign; value >>= 6
    while value:
        out.append(b|0x80); b=value&0x7f; value >>= 7
    out.append(b); return bytes(out)

def _vfloat(value): return _svarint(int(float(value)*682))
def _vvec(value): return b''.join(_vfloat(v) for v in value)
def _angle(value):
    return b''.join(int((float(v)%360.0)/360.0*65535).to_bytes(2,'big') for v in value)
def _block(kind,payload): return bytes((kind,))+_varint(len(payload))+payload
def _vec(data,key,default=(0,0,0)):
    value=data.get(key,default)
    if isinstance(value,dict): return tuple(float(value.get(k,0)) for k in ('x','y','z'))
    return tuple(float(v) for v in value)
def _utf(value):
    # java.io.DataOutput.writeUTF uses modified UTF-8 over UTF-16 code units.
    units=str(value).encode('utf-16-be')
    raw=bytearray()
    for i in range(0,len(units),2):
        code=(units[i]<<8)|units[i+1]
        if 1<=code<=0x7f: raw.append(code)
        elif code<=0x7ff:
            raw.extend((0xc0|(code>>6),0x80|(code&0x3f)))
        else:
            raw.extend((0xe0|(code>>12),0x80|((code>>6)&0x3f),0x80|(code&0x3f)))
    if len(raw)>65535: raise ValueError("CPM model metadata string is too long")
    return len(raw).to_bytes(2,'big')+bytes(raw)

def _cube_payload(data,parent_id):
    pos=_vec(data,'pos'); rot=_vec(data,'rotation'); size=_vec(data,'size')
    offset=_vec(data,'offset'); mesh_scale=_vec(data,'scale',(1,1,1))
    tex_size=max(0,min(255,int(data.get('textureSize',1) or 1)))
    has_mesh=any(abs(v)>0.001 for v in size)
    textured=has_mesh and bool(data.get('texture',True)) and tex_size!=0
    hidden=bool(data.get('hidden',False))
    mesh_scaled=any(abs(v-1)>0.001 for v in mesh_scale)
    uv_scaled=textured and tex_size!=1
    mc_scale=float(data.get('mcScale',0) or 0)
    flags=(int(has_mesh)<<0)|(int(textured)<<1)|(int(hidden)<<2)|(int(mesh_scaled)<<3)|(int(uv_scaled)<<4)|(int(has_mesh and abs(mc_scale)>0.0001)<<5)
    out=bytearray((flags,)); out.extend(_varint(parent_id)); out.extend(_vvec(pos)); out.extend(_angle(rot))
    if has_mesh:
        out.extend(_vvec(size)); out.extend(_vvec(offset))
        if textured:
            if uv_scaled: out.append(tex_size)
            out.extend(_varint(int(data.get('u',0)))); out.extend(_varint(int(data.get('v',0))))
        else:
            color=str(data.get('color','ffffff')).lstrip('#')
            try: rgb=int(color[:6],16)
            except ValueError: rgb=0xffffff
            out.extend(((rgb>>16)&255,(rgb>>8)&255,rgb&255))
        if abs(mc_scale)>0.0001: out.extend(int(max(-32768,min(32767,int(mc_scale*682)))).to_bytes(2,'big',signed=True))
    if mesh_scaled: out.extend(_vvec(mesh_scale))
    return bytes(out)

def _root_info(root,create_from=None,root_data=None):
    data=root_data if isinstance(root_data,dict) else json.loads(root.get('cpm_source_json','{}'))
    rid=str(root.get('cpm_root_id','')).lower()
    player_parts={'head':0,'body':1,'left_arm':2,'right_arm':3,'left_leg':4,'right_leg':5}
    root_models={'cape':0,'elytra_left':1,'elytra_right':2,'armor_helmet':3,'armor_body':4,
      'armor_left_arm':5,'armor_right_arm':6,'armor_leggings_body':7,'armor_left_leg':8,
      'armor_right_leg':9,'armor_left_foot':10,'armor_right_foot':11}
    is_model=rid in root_models
    if not is_model and rid not in player_parts: raise ValueError("Unsupported CPM root for native export: "+rid)
    pos=_vec(data,'pos'); rot=_vec(data,'rotation')
    hidden=not bool(data.get('show',True)); disable=bool(data.get('disableVanillaAnim',False))
    transform=any(abs(v)>0.1 for v in pos+rot)
    flags=(int(hidden)<<0)|(int(create_from is not None)<<1)|(int(is_model)<<2)|(int(transform)<<3)|(int(disable)<<4)
    out=bytearray((flags,)); out.append(root_models[rid] if is_model else player_parts[rid])
    if transform: out.extend(_vvec(pos)); out.extend(_angle(rot))
    if create_from is not None: out.extend(_varint(create_from))
    return bytes(out)

def _native_model_bytes(scene):
    iid=str(scene.get('cpm_import_id',''))
    roots=[o for o in scene.objects if o.get('cpm_import_id')==iid and 'cpm_root_index' in o]
    if not roots: raise ValueError("No CPM model roots are loaded")
    roots.sort(key=lambda o:int(o.get('cpm_root_index',0)))
    from . import export_cpmproject
    config_text=bpy.data.texts.get(str(scene.get('cpmproject_source_text','')))
    try: project_doc=json.loads(config_text.as_string()) if config_text else {}
    except (TypeError,ValueError): project_doc={}
    if not isinstance(project_doc,dict): project_doc={}
    if not isinstance(project_doc.get('skinSize'),dict): project_doc['skinSize']={'x':64,'y':64}
    root_data={}
    for root in roots:
        data=json.loads(root.get('cpm_source_json','{}'))
        if not isinstance(data,dict): raise ValueError("Invalid CPM root source data: "+root.name)
        data['show']=not root.hide_get()
        base_rotation=root.get('cpm_root_base_rotation')
        if base_rotation is not None and len(base_rotation)==3:
            delta=[math.degrees(root.rotation_euler[i]-float(base_rotation[i])) for i in range(3)]
            if any(abs(v)>1e-5 for v in delta):
                original=data.get('rotation',{})
                values=[float(original.get(k,0.0)) for k in ('x','y','z')]
                data['rotation']=export_cpmproject.to_vec3([values[i]+v for i,v in enumerate(export_cpmproject.inv_zy(delta))])
        base_location=root.get('cpm_root_base_location')
        if base_location is not None and len(base_location)==3:
            delta=[root.location[i]-float(base_location[i]) for i in range(3)]
            if any(abs(v)>1e-6 for v in delta):
                original=data.get('pos',{})
                values=[float(original.get(k,0.0)) for k in ('x','y','z')]
                data['pos']=export_cpmproject.to_vec3([values[i]+v for i,v in enumerate(export_cpmproject.inv_zy(delta))])
        root_fields=(('customPart','cpm_root_custom_part',bool),('dup','cpm_root_dup',bool),
            ('storeID','cpm_root_store_id',int),('showInEditor','cpm_root_show_in_editor',bool),
            ('locked','cpm_root_locked',bool),('disableVanillaAnim','cpm_root_disable_vanilla_anim',bool),
            ('name','cpm_root_name',str),('nameColor','cpm_root_name_color',int))
        for json_key,prop_key,convert in root_fields:
            if prop_key in root:
                value=convert(root[prop_key])
                if json_key in data or value:
                    data[json_key]=value
        had_children='children' in data
        ordered=sorted(root.children,key=lambda obj:(0,int(obj.get('cpm_index',0))) if 'cpm_index' in obj else (1,obj.name))
        if ordered or had_children: data['children']=[]
        for child in ordered:
            child_data=export_cpmproject.add_child(child,project_doc)
            if child_data is not None: data['children'].append(child_data)
        root_data[root]=data

    cube_records=[]; root_parts=[]; render_effects=[]; copy_specs=[]; store_to_id={}; next_id=10
    root_parent={}
    slot_ids={'left_hand':0,'right_hand':1,'head':2,'any_slot':3,'tool_slot':4,
              'left_shoulder':5,'right_shoulder':6,'api_slot':7}
    def emit_node(data,parent_id):
        nonlocal next_id
        cid=next_id; next_id+=1
        cube_records.append((cid,_cube_payload(data,parent_id)))
        if 'storeID' in data:
            try: store_to_id[int(data['storeID'])]=cid
            except (TypeError,ValueError): pass
        if isinstance(data.get('copyTransform'),dict):
            copy_specs.append((cid,data['copyTransform']))
            print("CPM_NATIVE_COPY_FOUND",cid,data['copyTransform'].get('storeID'))
        slot=str(data.get('itemRenderer','')).lower()
        if slot:
            if slot not in slot_ids: raise ValueError("Unsupported CPM item-renderer slot: "+slot)
            effect=bytes((7,))+_varint(cid)+bytes((slot_ids[slot],int(data.get('itemRendererSlotID',0))&255))
            render_effects.append(_block(8,effect))
        if data.get('glow'): render_effects.append(_block(8,bytes((0,))+_varint(cid)))
        if data.get('recolor'):
            color=str(data.get('color','ffffff')).lstrip('#')
            try: rgb=int(color[:6],16)
            except ValueError: rgb=0xffffff
            render_effects.append(_block(8,bytes((3,))+_varint(cid)+bytes(((rgb>>16)&255,(rgb>>8)&255,rgb&255))))
        if data.get('singleTex'): render_effects.append(_block(8,bytes((4,))+_varint(cid)))
        if data.get('faceUV'):
            faces=data['faceUV']; dirs=('up','down','north','south','east','west')
            face_mask=sum(1<<i for i,name in enumerate(dirs) if isinstance(faces.get(name),dict))
            payload=bytearray((5,)); payload.extend(_varint(cid)); payload.append(face_mask)
            for name in dirs:
                face=faces.get(name)
                if isinstance(face,dict):
                    for key in ('sx','sy','ex','ey'): payload.extend(_varint(int(face.get(key,0))))
                    rot=str(face.get('rot','0')).upper().replace('ROT_','')
                    payload.append({'0':0,'90':1,'180':2,'270':3}.get(rot,0))
            render_effects.append(_block(8,bytes(payload)))
        if data.get('extrude'): render_effects.append(_block(8,bytes((10,))+_varint(cid)))
        for child in data.get('children',[]) if isinstance(data.get('children',[]),list) else []:
            if isinstance(child,dict): emit_node(child,cid)
    for root in roots:
        data=root_data[root]; rid=str(root.get('cpm_root_id','')).lower()
        custom=rid in {v[0] for v in ROOTS}; duplicate=bool(data.get('dup',False))
        if custom or duplicate:
            fake_id=next_id; next_id+=1
            root_parent[root]=fake_id
            fake={'pos':data.get('pos',(0,0,0)),'rotation':data.get('rotation',(0,0,0)),'size':(0,0,0)}
            cube_records.append((fake_id,_cube_payload(fake,6)))
            root_parts.append(_block(22,_root_info(root,fake_id,data)))
        else:
            root_parent[root]={'head':0,'body':1,'left_arm':2,'right_arm':3,'left_leg':4,'right_leg':5}.get(rid)
            if root_parent[root] is None: raise ValueError("Unknown root type: "+rid)
            root_parts.append(_block(22,_root_info(root,None,data)))
        for child in data.get('children',[]) if isinstance(data.get('children',[]),list) else []:
            if isinstance(child,dict): emit_node(child,root_parent[root])
    print("CPM_NATIVE_COPY_COUNTS",len(copy_specs),len(store_to_id),len(cube_records))
    for to_id,spec in copy_specs:
        try: from_id=store_to_id[int(spec.get('storeID'))]
        except (KeyError,TypeError,ValueError):
            raise ValueError("CPM copyTransform references a missing source storeID")
        flags=0
        for bit,key in enumerate(('px','py','pz','rx','ry','rz','sx','sy','sz','cv','r','additive')):
            value=spec.get('color',False) if key=='r' and 'r' not in spec else spec.get(key,False)
            if bool(value): flags|=1<<bit
        multiply=float(spec.get('multiply',1.0) or 1.0)
        if abs(multiply-1.0)>0.01: flags|=1<<14
        payload=bytearray((14,)); payload.extend(_varint(from_id)); payload.extend(_varint(to_id)); payload.extend(_varint(flags))
        if flags&(1<<14): payload.extend(struct.pack('>f',multiply))
        render_effects.append(_block(8,bytes(payload)))
    cube_records.sort(key=lambda item:item[0])
    if cube_records:
        cube_payload=_varint(len(cube_records))+b''.join(payload for _,payload in cube_records)
        root_parts.insert(0,_block(21,cube_payload))
    skin_type=0 if str(scene.get('cpm_skin_type','default')).lower()=='slim' else 1
    parts=[_block(11,bytes((skin_type,)))]
    from .texture_sheet_tools import _sheet_images
    import tempfile
    images=_sheet_images(scene)
    sheet_ids={'skin':0,'list_icon':1,'cape':2,'elytra':3,'armor1':4,'armor2':5}
    for sheet in ('skin','list_icon','cape','elytra','armor1','armor2'):
        img=images.get(sheet)
        if img is None: continue
        with tempfile.NamedTemporaryFile(suffix='.png',delete=False) as tmp: temp_path=tmp.name
        try:
            old=(img.filepath_raw,img.file_format)
            try: img.filepath_raw=temp_path; img.file_format='PNG'; img.save()
            finally: img.filepath_raw,img.file_format=old
            with open(temp_path,'rb') as stream: png=stream.read()
        finally:
            try: os.unlink(temp_path)
            except OSError: pass
        w,h=map(int,img.size)
        payload=bytes((sheet_ids[sheet],))+int(w).to_bytes(2,'big',signed=True)+int(h).to_bytes(2,'big',signed=True)+_varint(len(png))+png
        parts.append(_block(17,payload))
    parts.extend(root_parts); parts.extend(render_effects); parts.append(_block(0,b''))
    body=b''.join(parts); checksum=sum(body)&0xffff
    return bytes((0x53,))+body+checksum.to_bytes(2,'big')

def _cpmmodel_file(model_bytes,name,desc=''):
    # CPM's .cpmmodel container: header, metadata, model payload, optional extras, checksum.
    body=_utf(name)+_utf(desc)+_varint(len(model_bytes))+model_bytes+_varint(0)+_varint(0)
    return bytes((0x53,))+body+(sum(body)&0xffff).to_bytes(2,'big')

def _project(scene):
    iid = str(scene.get('cpm_import_id',''))
    name = scene.get('cpmproject_source_text','')
    block = bpy.data.texts.get(name) if name else None
    if not iid or block is None: raise ValueError("Open or create a CPM project first")
    data = json.loads(block.as_string())
    if not isinstance(data,dict) or not isinstance(data.get('elements'),list):
        raise ValueError("The active CPM config has no elements array")
    return iid,block,data

def _sheet(root):
    rid = str(root).lower()
    if rid == 'cape': return 'cape'
    if rid.startswith('elytra_'): return 'elytra'
    if rid.startswith('armor_'):
        return 'armor2' if rid in {'armor_leggings_body','armor_left_leg','armor_right_leg'} else 'armor1'
    return 'skin'

ROOT_GROUPS = (
 ('cape','Cape','Create the CPM cape root'),
 ('elytra','Elytra','Create both CPM elytra roots'),
 ('armor','Armor','Create all nine CPM armor roots'),
)
_GROUP_MEMBERS = {
 'cape': ('cape',),
 'elytra': ('elytra_left','elytra_right'),
 'armor': ('armor_helmet','armor_body','armor_left_arm','armor_right_arm',
           'armor_leggings_body','armor_left_leg','armor_right_leg','armor_left_foot','armor_right_foot'),
}

class CPMAddRootGroup(Operator):
    bl_idname='minecraft.add_cpm_root_group'; bl_label='Add CPM Root Group'; bl_options={'REGISTER','UNDO'}
    root_group: EnumProperty(name='Root Group',items=ROOT_GROUPS,default='cape')
    def invoke(self,context,event): return context.window_manager.invoke_props_dialog(self,width=420)
    def execute(self,context):
        try:
            iid,block,doc=_project(context.scene)
            members=_GROUP_MEMBERS[self.root_group]
            existing={str(o.get('cpm_root_id','')).lower() for o in context.scene.objects
                      if o.get('cpm_import_id')==iid and 'cpm_root_index' in o}
            missing=[rid for rid in members if rid not in existing]
            if not missing: raise ValueError("This CPM root group already exists")
            if len(doc['elements'])+len(missing)>256: raise ValueError("CPM root element limit reached")
            created=[]
            for rid in missing:
                elem={'id':rid,'show':True,'showInEditor':True,'locked':False,
                      'pos':{'x':0,'y':0,'z':0},'rotation':{'x':0,'y':0,'z':0},
                      'dup':False,'disableVanillaAnim':False,'name':'','nameColor':0,
                      'storeID':_next_store_id(context.scene)}
                index=len(doc['elements']); doc['elements'].append(elem)
                obj=bpy.data.objects.new(rid,None); obj.empty_display_type='PLAIN_AXES'
                obj.empty_display_size=.5; context.scene.collection.objects.link(obj)
                obj['cpm_source_json']=json.dumps(elem,separators=(',',':'))
                obj['cpm_root_is_group']=True; obj['cpm_unsupported_root']=False
                obj['cpm_import_id']=iid; obj['cpm_root_index']=index
                obj['cpm_root_base_location']=list(obj.location); obj['cpm_root_base_rotation']=list(obj.rotation_euler)
                obj['cpm_root_id']=rid; obj['cpm_root_custom_part']=False; obj['cpm_root_dup']=False
                obj['cpm_root_store_id']=str(elem['storeID']); obj['cpm_root_show_in_editor']=True
                obj['cpm_root_locked']=False; obj['cpm_root_disable_vanilla_anim']=False
                obj['cpm_root_name']=''; obj['cpm_root_name_color']=0; obj['cpm_root_texture_sheet']=_sheet(rid)
                created.append(obj)
            block.clear(); block.write(json.dumps(doc,ensure_ascii=False,separators=(',',':')))
            self.report({'INFO'},'Added CPM {} root group ({} root parts)'.format(self.root_group,len(created)))
            return {'FINISHED'}
        except Exception as exc: self.report({'ERROR'},str(exc)[:240]); return {'CANCELLED'}

def _slots(operator,context,slots):
    iid=str(context.scene.get('cpm_import_id','')); roots={}
    for obj in context.scene.objects:
        if obj.get('cpm_import_id')==iid and 'cpm_root_index' in obj:
            roots.setdefault(str(obj.get('cpm_root_id','')).lower(),obj)
    parents={'left_hand':'left_arm','right_hand':'right_arm','head':'head',
             'left_shoulder':'body','right_shoulder':'body'}
    count=0
    for slot in slots:
        if any(o.get('cpm_item_renderer')==slot and o.get('cpm_import_id')==iid for o in context.scene.objects): continue
        parent=roots.get(parents[slot])
        if parent is None: continue
        data=_base_data('Item Renderer '+slot,_next_store_id(context.scene),(0,0,0),(0,0,0),(0,0,0),(0,0),0,False)
        data['itemRenderer']=slot
        obj=_new_cube(parent,data,tuple(context.scene.get('cpm_skin_size',(64,64))),'item_renderer')
        obj['cpm_item_renderer']=slot; count+=1
    operator.report({'INFO'},'Added {} CPM item-renderer slot(s)'.format(count))
    return {'FINISHED'} if count else {'CANCELLED'}

class CPMAddItemHoldPositions(Operator):
    bl_idname='minecraft.add_cpm_item_hold_positions'; bl_label='Add Item Hold Positions'; bl_options={'REGISTER','UNDO'}
    def execute(self,context): return _slots(self,context,('left_hand','right_hand','head'))

class CPMAddParrots(Operator):
    bl_idname='minecraft.add_cpm_parrots'; bl_label='Add Parrot Positions'; bl_options={'REGISTER','UNDO'}
    def execute(self,context): return _slots(self,context,('left_shoulder','right_shoulder'))

class CPMConvertModelToCustom(Operator):
    bl_idname='minecraft.convert_cpm_model_to_custom'; bl_label='Convert Model to Custom'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context):
        iid=str(context.scene.get('cpm_import_id',''))
        return any(o.get('cpm_import_id')==iid and 'cpm_root_index' in o for o in context.scene.objects)
    def execute(self,context):
        count=0; iid=str(context.scene.get('cpm_import_id',''))
        roots=sorted((o for o in context.scene.objects
            if o.get('cpm_import_id')==iid and 'cpm_root_index' in o),
            key=lambda o:int(o.get('cpm_root_index',0)))
        for root in roots:
            if root.get('cpm_model_converted_custom') or root.hide_get(): continue
            try: src=json.loads(root.get('cpm_source_json','{}'))
            except (TypeError,ValueError): src={}
            if not bool(src.get('show',True)): continue
            rid=str(root.get('cpm_root_id','')).lower()
            default=import_cpmproject.alex_model.get(rid) or import_cpmproject.cpm_root_model.get(rid)
            if not default: continue
            uv=default.get('uv',(0,0)); uv=[uv.get('x',0),uv.get('y',0)] if isinstance(uv,dict) else uv
            data=_base_data(rid.replace('_',' ').title(),_next_store_id(context.scene),
                default.get('pos',(0,0,0)),default.get('offset',(0,0,0)),default.get('size',(1,1,1)),
                uv or (0,0),default.get('mcScale',0),True)
            data['mirror']=bool(default.get('mirror',False))
            child=_new_cube(root,data,tuple(context.scene.get('cpm_skin_size',(64,64))),'converted_custom')
            child['cpm_model_converted_custom']=True
            root.hide_set(True); root['cpm_model_converted_custom']=True; root['cpm_root_custom_part']=True
            src['show']=False; root['cpm_source_json']=json.dumps(src,separators=(',',':'))
            count+=1
        self.report({'INFO'},'Converted {} vanilla/root parts to custom geometry'.format(count))
        return {'FINISHED'} if count else {'CANCELLED'}

class CPMNewTemplate(Operator):
    bl_idname='minecraft.new_cpm_template'; bl_label='New Template'; bl_options={'REGISTER','UNDO'}
    name: StringProperty(name='Template Name',default='New CPM Template',maxlen=128)
    def invoke(self,context,event): return context.window_manager.invoke_props_dialog(self)
    def execute(self,context):
        import hashlib
        name=self.name.strip()
        if not name: self.report({'ERROR'},'Template name cannot be empty'); return {'CANCELLED'}
        key=hashlib.sha256((name+str(len(bpy.data.texts))).encode()).hexdigest()[:16]
        url='blender://template/'+key; block=bpy.data.texts.new('CPM_TEMPLATE_'+key)
        block.write(json.dumps({'name':name,'desc':'','cubes':[],'args':[]},indent=2))
        mapping=json.loads(context.scene.get('cpm_template_loaded','{}')); mapping[url]=block.name
        context.scene['cpm_template_loaded']=json.dumps(mapping,separators=(',',':'))
        context.scene['cpm_template_selected']=url; context.scene['cpm_template_status']='Created blank local template'
        return {'FINISHED'}

class CPMConvertTemplateToModel(Operator):
    bl_idname='minecraft.convert_cpm_template_to_model'; bl_label='Convert Template to Model'; bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context): return any(o.get('cpm_template_key') for o in context.selected_objects)
    def execute(self,context):
        count=0
        for obj in context.selected_objects:
            if not obj.get('cpm_template_key'): continue
            try: src=json.loads(obj.get('cpm_source_json','{}'))
            except (TypeError,ValueError): src={}
            for key in ('cpmTemplateKey','cpmTemplateCubeId','cpmTemplateSource','cpmTemplateArguments'): src.pop(key,None)
            obj['cpm_source_json']=json.dumps(src,separators=(',',':'))
            for key in ('cpm_template_key','cpm_template_cube_id','cpm_template_arguments'):
                if key in obj: del obj[key]
            obj['cpm_generated_kind']='model'; count+=1
        self.report({'INFO'},'Converted {} template element(s) to model cubes'.format(count))
        return {'FINISHED'} if count else {'CANCELLED'}

def _images(scene):
    from .texture_sheet_tools import _sheet_images
    return _sheet_images(scene)

def _sheet_obj(obj):
    p=obj.parent
    while p is not None and 'cpm_root_index' not in p: p=p.parent
    return _sheet(p.get('cpm_root_id','skin')) if p else 'skin'

def _rect(img,x,y,w,h,color):
    W,H=int(img.size[0]),int(img.size[1]); x0=max(0,int(x)); y0=max(0,int(y)); x1=min(W,int(x+w)); y1=min(H,int(y+h))
    if x1<=x0 or y1<=y0: return
    px=list(img.pixels[:])
    for cy in range(y0,y1):
        by=H-1-cy
        for cx in range(x0,x1):
            i=(by*W+cx)*4; px[i:i+4]=color
    img.pixels[:]=px

def _paint_uv(obj,img):
    try: d=json.loads(obj.get('cpm_source_json','{}'))
    except (TypeError,ValueError): return False
    if not d.get('texture',True): return False
    if isinstance(d.get('faceUV'),dict):
        for f in d['faceUV'].values():
            if isinstance(f,dict):
                x,y=f.get('sx',0),f.get('sy',0); _rect(img,x,y,f.get('ex',x)-x,f.get('ey',y)-y,(.53,.53,.53,1))
        return True
    z=d.get('size',{})
    try:
        ts=abs(int(d.get('textureSize',1))); x=int(d.get('u',0))*ts; y=int(d.get('v',0))*ts
        dx,dy,dz=(int(math.ceil(float(z.get(k,0))*ts)) for k in ('x','y','z'))
    except (TypeError,ValueError,OverflowError): return False
    if ts<=0: return False
    rects=((x+dx+dz,y+dz,dz,dy,(1,0,0,1)),(x,y+dz,dz,dy,(.87,0,0,1)),
           (x+dz,y,dx,dz,(0,1,0,1)),(x+dz+dx,y,dx,dz,(0,.87,0,1)),
           (x+dz,y+dz,dx,dy,(0,0,1,1)),(x+2*dz+dx,y+dz,dx,dy,(0,0,.87,1)))
    for r in rects: _rect(img,*r)
    return True

def _make_uv(context,export=False):
    objs=[o for o in context.selected_objects if o.type=='MESH' and o.get('cpm_source_json')]
    if not objs: raise ValueError('Select textured CPM cube elements first')
    sheets={_sheet_obj(o) for o in objs}
    if len(sheets)!=1: raise ValueError('Export or fill one CPM texture sheet at a time')
    sheet=next(iter(sheets)); base=_images(context.scene).get(sheet)
    if base is None: raise ValueError('The {} texture sheet is not loaded'.format(sheet))
    if export:
        name='CPM_UV_Map_'+sheet
        img=bpy.data.images.get(name) or bpy.data.images.new(name,width=int(base.size[0]),height=int(base.size[1]),alpha=True)
        if tuple(img.size)!=tuple(base.size): img.scale(int(base.size[0]),int(base.size[1]))
        img.pixels[:]=[0.0]*(int(img.size[0])*int(img.size[1])*4)
    else: img=base
    n=sum(int(_paint_uv(o,img)) for o in objs); img.update()
    if not n: raise ValueError('No supported textured CPM elements selected')
    return img,n

class CPMFillUVGuide(Operator):
    bl_idname='minecraft.fill_cpm_uv_guide'; bl_label='Fill UV'; bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        try: img,n=_make_uv(context); self.report({'INFO'},'Filled CPM UV guide on {} element(s)'.format(n)); return {'FINISHED'}
        except Exception as e: self.report({'ERROR'},str(e)[:240]); return {'CANCELLED'}

class CPMExportUVMap(Operator):
    bl_idname='minecraft.export_cpm_uv_map'; bl_label='Export UV Map'; bl_options={'REGISTER'}
    filename_ext='.png'; filepath: StringProperty(subtype='FILE_PATH',default='cpm_uv_map.png')
    def invoke(self,context,event): context.window_manager.fileselect_add(self); return {'RUNNING_MODAL'}
    def execute(self,context):
        try:
            img,n=_make_uv(context,True); old=(img.filepath_raw,img.file_format)
            try: img.filepath_raw=os.path.abspath(self.filepath); img.file_format='PNG'; img.save()
            finally: img.filepath_raw,img.file_format=old
            self.report({'INFO'},'Exported UV map for {} element(s)'.format(n)); return {'FINISHED'}
        except Exception as e: self.report({'ERROR'},str(e)[:240]); return {'CANCELLED'}

class CPMExportCPMOutput(Operator):
    bl_idname='minecraft.export_cpm_native_output'; bl_label='Export CPM Native Output'; bl_options={'REGISTER'}
    mode: EnumProperty(name='Format',items=(('SKIN_PNG','Skin PNG',''),('TEMPLATE_JSON','Template JSON',''),('CPMMODEL','.cpmmodel',''),('BASE64','Base64','')),default='SKIN_PNG')
    filepath: StringProperty(subtype='FILE_PATH',default='cpm_export.png')
    def invoke(self,context,event): return context.window_manager.invoke_props_dialog(self,width=420)
    def draw(self,context):
        self.layout.prop(self,'mode'); self.layout.prop(self,'filepath')
    def execute(self,context):
        try:
            if self.mode=='SKIN_PNG':
                img=_images(context.scene).get('skin')
                if img is None: raise ValueError('The CPM skin image is not loaded')
                old=(img.filepath_raw,img.file_format)
                try: img.filepath_raw=os.path.abspath(self.filepath); img.file_format='PNG'; img.save()
                finally: img.filepath_raw,img.file_format=old
            elif self.mode=='TEMPLATE_JSON':
                from .generator_template_common import _template_document
                _,doc=_template_document(context.scene)
                with open(os.path.abspath(self.filepath),'w',encoding='utf-8') as f: json.dump(doc,f,ensure_ascii=False,indent=2)
            elif self.mode in {'CPMMODEL','BASE64'}:
                model_bytes=_native_model_bytes(context.scene)
                if self.mode=='BASE64':
                    payload=base64.b64encode(model_bytes).decode('ascii')
                    with open(os.path.abspath(self.filepath),'w',encoding='ascii') as f: f.write(payload)
                else:
                    name=str(context.scene.get('cpm_description_name') or context.scene.get('cpmproject_name') or 'CPM Model')
                    desc=str(context.scene.get('cpm_description_text') or '')
                    payload=_cpmmodel_file(model_bytes,name,desc)
                    with open(os.path.abspath(self.filepath),'wb') as f: f.write(payload)
            else: raise ValueError('Unsupported CPM export format')
            self.report({'INFO'},'Exported '+self.mode); return {'FINISHED'}
        except Exception as e: self.report({'ERROR'},str(e)[:240]); return {'CANCELLED'}

CLASSES=(CPMAddRootGroup,CPMConvertModelToCustom,CPMAddItemHoldPositions,CPMAddParrots,
         CPMNewTemplate,CPMConvertTemplateToModel,CPMFillUVGuide,CPMExportUVMap,CPMExportCPMOutput)
def register():
    for cls in CLASSES: bpy.utils.register_class(cls)
def unregister():
    for cls in reversed(CLASSES):
        try: bpy.utils.unregister_class(cls)
        except RuntimeError: pass
