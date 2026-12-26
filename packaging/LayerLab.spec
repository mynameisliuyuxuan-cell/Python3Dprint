from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, copy_metadata
ROOT=Path(SPECPATH).parent
app=ROOT/'1208'
own=[p.stem for p in app.glob('*.py') if not p.name.startswith(('test_','build_'))]+['image_relief','image_relief_viewer']
datas=[]
for p in app.glob('*.py'):
    if p.stem in own:datas.append((str(p),'app/1208'))
for p in app.glob('*.qss'):datas.append((str(p),'app/1208'))
for folder in ('icons','assets','samples/实用测试模型'):
    datas.append((str(app/folder),'app/1208/'+folder))
for source,target in [('1117/image_relief.py','app/1117'),('1117/image_relief_viewer.py','app/1117'),('1117/viewer_dark.qss','app/1117'),('1117/ui_icons','app/1117/ui_icons'),('1110/model_viewer.py','app/1110'),('1027/prusa_support_bridge.py','app/1027')]:
    datas.append((str(ROOT/source),target))
for name in ('main.py','README.md','LICENSE','LICENSE_SCOPE.md','THIRD_PARTY_NOTICES.md','requirements.txt','requirements-build.txt','requirements-ai.txt','pyproject.toml'):
    datas.append((str(ROOT/name),'app'))
datas.append((str(ROOT/'packaging'),'app/packaging'))
datas.append((str(ROOT/'build/third_party_licenses'),'licenses'))
for package in ('PyQt6','PyQt6-Qt6','PyQt6-sip','vtk','numpy','trimesh','manifold3d','opencv-python','matplotlib','pillow'):
    datas+=copy_metadata(package)
for folder in ('1215','1222'):
    for p in (ROOT/folder).glob('*.py'):
        if not p.name.startswith('check_'):
            datas.append((str(p),'app/'+folder))
datas.append((str(ROOT/'1027/ORIGAMI_Chat_Free.obj'),'app/1027'))
for name in ('face_login.py','expression_actions.py','qr_scanner.py'):
    datas.append((str(ROOT/'1124'/name),'app/1124'))
for name in ('landmark106.onnx','sface.onnx','yunet.onnx'):
    datas.append((str(ROOT/'1124/models'/name),'app/1124/models'))
datas += copy_metadata('zxing-cpp')
hidden=['zxingcpp','hashlib','secrets','ctypes','psutil','PyQt6.QtCore','PyQt6.QtGui','PyQt6.QtWidgets','PyQt6.QtSvg','PyQt6.QtTest','numpy','cv2','manifold3d','vtk','vtkmodules.qt.QVTKRenderWindowInteractor','unittest.mock','networkx']
hidden+=collect_submodules('vtkmodules')+collect_submodules('trimesh')
a=Analysis([str(ROOT/'main.py')],pathex=[],binaries=[],datas=datas,hiddenimports=hidden,
           excludes=own+['torch','torchvision','transformers','huggingface_hub','onnxruntime','PySide6','PySide2','PyQt5','tkinter'],noarchive=False)
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='LayerLab',console=False,debug=False,
        icon=str(ROOT/'assets/brand/layerlab.ico'),version=str(ROOT/'packaging/version_info.txt'))
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='LayerLab')
