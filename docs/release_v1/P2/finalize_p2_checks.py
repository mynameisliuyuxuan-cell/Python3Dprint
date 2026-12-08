from pathlib import Path
import os,subprocess,sys,json
root=Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint');out=root/'docs'/'release_v1'/'P2'
run=subprocess.run([sys.executable,'run_release_p2.py']);assert run.returncode==0
results=[]
for name,screen,factor in (('100',None,'0.6666666667'),('125','1.25',None),('150',None,None),('200','2',None)):
    env=os.environ.copy();env.pop('QT_SCREEN_SCALE_FACTORS',None);env.pop('QT_SCALE_FACTOR',None)
    if screen:env['QT_SCREEN_SCALE_FACTORS']=screen
    if factor:env['QT_SCALE_FACTOR']=factor
    result=subprocess.run([sys.executable,'check_p2_ui.py'],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (out/f'ui_pipeline_{name}.log').write_bytes(result.stdout)
    assert result.returncode==0,(name,result.stdout)
    parsed=json.loads(result.stdout.decode().strip().splitlines()[-1]);results.append(parsed)
    print('DPI',name,parsed,flush=True)
(out/'ui_checks.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
