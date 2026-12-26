"""LayerLab source and frozen entry point; independent of the process working directory."""
from pathlib import Path
import sys,os

def main():
    root=Path(sys._MEIPASS)/'app' if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
    sys.path.insert(0,str(root/'1208'))
    if '--acceptance-dir' in sys.argv:
        import access_1208
        if access_1208.PROFILE.exists():
            raise RuntimeError('请使用独立的未启用安全锁的测试账户运行验收。')
        import acceptance_runner_1208
        return acceptance_runner_1208.main()
    from experience_1208 import main as launch
    return launch()

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception:
        import traceback,tempfile
        folder=Path(os.environ.get('LOCALAPPDATA',tempfile.gettempdir()))/'LayerLab'
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'startup_error.log').write_text(traceback.format_exc(),encoding='utf-8')
        raise
