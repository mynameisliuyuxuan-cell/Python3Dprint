"""Local optional dependencies. No downloads, no imports of torch at startup."""
from pathlib import Path
from functools import lru_cache
import importlib.util,os,re,shutil,subprocess,sys
from PyQt6.QtWidgets import QDialog,QVBoxLayout,QLabel,QPushButton,QFileDialog,QHBoxLayout,QMessageBox

def prusa_candidates(settings):
    if 'LAYERLAB_PRUSA_EXE' in os.environ:
        return [Path(os.environ['LAYERLAB_PRUSA_EXE'])]
    saved=str(settings.value('external/prusa',''))
    if saved:return [Path(saved)]
    paths=[]
    for key in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
        if os.environ.get(key):
            root=Path(os.environ[key]);paths += [root/'Prusa3D/PrusaSlicer/prusa-slicer-console.exe',root/'PrusaSlicer/prusa-slicer-console.exe']
    found=shutil.which('prusa-slicer-console.exe')
    if found:paths.append(Path(found))
    return paths

@lru_cache(maxsize=8)
def probe_prusa(path,mtime):
    try:
        result=subprocess.run([path,'--help'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=12,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        match=re.search(r'PrusaSlicer[- ](\d+\.\d+\.\d+)',result.stdout.decode('utf-8',errors='replace'))
        if match:return match.group(1)
    except (OSError,subprocess.SubprocessError):pass
    return None

def find_prusa(settings):
    for path in prusa_candidates(settings):
        if path.is_file() and path.suffix.lower()=='.exe':
            version=probe_prusa(str(path.resolve()),path.stat().st_mtime_ns)
            if version:return path.resolve(),version
    return None,None

def local_dpt(settings):
    explicit=os.environ.get('LAYERLAB_DPT_MODEL') or str(settings.value('external/dpt',''))
    if explicit:
        paths=[Path(explicit)]
    else:
        hub=Path(os.environ.get('HF_HUB_CACHE') or (Path(os.environ.get('HF_HOME',str(Path.home()/'.cache/huggingface')))/'hub'))
        paths=[hub]
    for root in paths:
        candidates=[root]
        snapshots=root/'models--Intel--dpt-large/snapshots'
        if snapshots.is_dir():candidates.extend(sorted(snapshots.iterdir(),reverse=True))
        for p in candidates:
            if (p/'config.json').is_file() and (p/'preprocessor_config.json').is_file() and (any(p.glob('*.safetensors')) or (p/'pytorch_model.bin').is_file()):return p.resolve()
    return None

def ai_available():
    return not getattr(sys,'frozen',False) and all(importlib.util.find_spec(name) is not None for name in ('torch','transformers'))

def apply(w):
    settings=w.experience.settings
    # An explicit environment choice is never silently replaced by another executable.
    path,version=find_prusa(settings)
    w.prusa_available=path is not None
    w.runtime_prusa=(str(path) if path else '',version)
    w.support_summary.setText(f'PrusaSlicer {version} · 本机外部切片器' if path else '未配置 PrusaSlicer：模型加工和灰度浮雕可正常使用；从“文件 → 外部依赖设置”配置切片器。')
    if path:os.environ['LAYERLAB_PRUSA_EXE']=str(path)
    w.update_preview_action()
    model=local_dpt(settings)
    if model:os.environ['LAYERLAB_DPT_MODEL']=str(model)
    if not ai_available():w.mode.setCurrentIndex(1)

def show_dialog(w):
    if w.future is not None or w.relief_future is not None:
        QMessageBox.information(w,'切片进行中','请先完成或取消当前计算，再修改外部依赖设置。');return
    dialog=QDialog(w);dialog.setWindowTitle('外部依赖设置');dialog.resize(680,360);layout=QVBoxLayout(dialog)
    status=QLabel();status.setWordWrap(True);layout.addWidget(status)
    def refresh():
        p,v=w.runtime_prusa;model=local_dpt(w.experience.settings)
        status.setText(f'PrusaSlicer：{v or "未找到"}\n{p or "未配置"}\n\nDPT 本地模型：{model or "未找到已有权重"}\n'+('源码 AI 依赖可用' if ai_available() else '基础版不含 AI 推理依赖：照片深度请使用完整源码环境')+'\n灰度高度图无需 DPT，可直接生成浮雕。不会自动下载权重。')
    def choose_prusa():
        path,_=QFileDialog.getOpenFileName(dialog,'选择 PrusaSlicer 控制台程序','','可执行程序 (*.exe)')
        if not path:return
        p=Path(path);version=probe_prusa(str(p),p.stat().st_mtime_ns)
        if not version:QMessageBox.warning(dialog,'无效切片器','该文件未返回可识别的 PrusaSlicer 版本。');return
        w.experience.settings.setValue('external/prusa',path);os.environ['LAYERLAB_PRUSA_EXE']=path;apply(w);refresh()
    def choose_dpt():
        path=QFileDialog.getExistingDirectory(dialog,'选择现有 DPT 快照目录或 Hugging Face hub 缓存')
        if path:
            w.experience.settings.setValue('external/dpt',path);os.environ['LAYERLAB_DPT_MODEL']=path
            # Resolve either a snapshot or hub, without importing or downloading the model.
            model=local_dpt(w.experience.settings)
            if model:os.environ['LAYERLAB_DPT_MODEL']=str(model)
            else:QMessageBox.information(dialog,'未找到权重','该目录未包含完整 DPT 配置与权重，普通模型功能不受影响。')
            from image_relief import depth_model
            depth_model.cache_clear()
            refresh()
    for text,callback in (('指定 PrusaSlicer 程序…',choose_prusa),('指定已有 DPT 模型 / 缓存…',choose_dpt)):
        b=QPushButton(text);b.clicked.connect(callback);layout.addWidget(b)
    close=QPushButton('关闭');close.clicked.connect(dialog.accept);layout.addWidget(close);refresh();dialog.exec()
