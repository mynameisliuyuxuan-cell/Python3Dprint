"""Copy a candidate outside the checkout; sanitize development variables; verify frozen full/degraded modes."""
from pathlib import Path
import subprocess,os,shutil,json,time,tempfile
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/release_v1/Porous'
OUT.mkdir(parents=True,exist_ok=True)
base=Path(tempfile.mkdtemp(prefix='LayerLab 独立验收 空格 '));target=base/'LayerLab'
shutil.copytree(ROOT/'dist/porous/LayerLab',target)
records=[]
for mode in ('full','no_prusa'):
    env={k.upper():v for k,v in os.environ.items()}
    for key in list(env):
        if key.startswith(('PYTHON','HF_','LAYERLAB_','QT_PLUGIN','QT_QPA_PLATFORM_PLUGIN')):env.pop(key,None)
    system=Path(os.environ.get('SystemRoot','C:/Windows'));env['PATH']=str(system/'System32')+';'+str(system)
    trial=OUT/('packaged_'+mode);trial.mkdir(exist_ok=True);env['LOCALAPPDATA']=str(trial/'local_appdata')
    args=[str(target/'LayerLab.exe'),'--acceptance-dir',str(trial)]
    if mode=='no_prusa':args.append('--no-prusa')
    start=time.perf_counter();p=subprocess.Popen(args,cwd=base,env=env)
    print('Frozen acceptance',mode,'PID',p.pid,flush=True)
    try:code=p.wait(timeout=150)
    except subprocess.TimeoutExpired:p.terminate();p.wait(timeout=15);code='timeout'
    import hashlib
    result=dict(mode=mode,bundle_hash=hashlib.sha256((target/'LayerLab.exe').read_bytes()).hexdigest(),executable=str(target/'LayerLab.exe'),pid=p.pid,exit_code=code,elapsed=time.perf_counter()-start,working_directory=str(base),path_sanitized=True,process_exited=p.poll() is not None)
    if (trial/'acceptance.json').exists():
        detail=json.loads((trial/'acceptance.json').read_text(encoding='utf-8'))
        result['passed']=bool(detail.get('passed'))
        result['independent_imports']=all(str(ROOT).casefold() not in path.casefold() for path in detail['sys_path'])
        if not result['passed']:result['error']=detail.get('error')
    command=f"@(Get-CimInstance Win32_Process -Filter 'ParentProcessId = {p.pid}' | Select-Object ProcessId,Name) | ConvertTo-Json -Compress"
    probe=subprocess.run([str(system/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-Command',command],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=25)
    result['remaining_children']=json.loads(probe.stdout.decode('utf-8-sig',errors='replace')) if probe.stdout.strip() else []
    result['process_probe_exit']=probe.returncode
    records.append(result);print(json.dumps(result,ensure_ascii=False),flush=True)
    (OUT/'isolated_launch.json').write_text(json.dumps(records,indent=2,ensure_ascii=False),encoding='utf-8')
    if code!=0 or not result.get('passed') or not result.get('independent_imports') or result['remaining_children'] or result['process_probe_exit']!=0:raise SystemExit(1)
print('Both frozen modes passed from:',base,flush=True)
