bl_info = {
    "name": "Minecraft CPMProject",
    "author": "Ximmer; maintained by contributors",
    "version": (1, 1, 0),
    "blender": (4, 0, 0),
    "location": "File > Import/Export",
    "description": "Blender CPM project import/export and authoring tools",
    "warning": "",
    "tracker_url": "https://github.com/JamesHarris92/blender-cpmproject-fork/issues",
    "category": "Import-Export",
}

from . import io_scene_cpmproject

# reload imported modules
import importlib
importlib.reload(io_scene_cpmproject)

def register():
    io_scene_cpmproject.register()

def unregister():
    io_scene_cpmproject.unregister()