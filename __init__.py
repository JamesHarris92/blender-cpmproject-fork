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
from .io_scene_cpmproject import generator_tools

# reload imported modules
import importlib
importlib.reload(io_scene_cpmproject)
importlib.reload(generator_tools)


def register():
    io_scene_cpmproject.register()
    generator_tools.register()


def unregister():
    generator_tools.unregister()
    io_scene_cpmproject.unregister()
