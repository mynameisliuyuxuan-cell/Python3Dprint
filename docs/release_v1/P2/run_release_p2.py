from pathlib import Path
import sys,subprocess,json,shutil,hashlib
root=Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint');out=root/'docs'/'release_v1'/'P2';out.mkdir(parents=True,exist_ok=True)
p1=root/'docs'/'release_v1'/'P1'
shutil.copytree(p1/'before',out/'before',dirs_exist_ok=True)
def run(name,path,cwd=root):
    result=subprocess.run([sys.executable,str(path)],cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (out/(name+'.log')).write_bytes(result.stdout)
    print(name,result.returncode,flush=True)
    if result.returncode:raise RuntimeError(name+' failed')
for name in ('test_mesh_1208.py','test_practical_1208.py'):run(name,root/'1208'/name)
source=(p1/'capture_P1.py').read_text(encoding='utf-8').replace("Path('before')","Path('after')")
(out/'capture_P2.py').write_text(source,encoding='utf-8');run('capture',out/'capture_P2.py',out)
baseline=json.loads((p1/'before'/'metrics.json').read_text());metrics=json.loads((out/'after'/'metrics.json').read_text())
assert baseline==metrics,(baseline,metrics)
protected=['1208/mesh_tools_1208.py','1117/image_relief.py','1117/image_relief_viewer.py','1110/model_viewer.py','1027/prusa_support_bridge.py']
hashes={key.replace('\\','/'):value for key,value in json.loads((p1/'source_sha256.json').read_text()).items()}
for name in protected:assert hashlib.sha256((root/name).read_bytes()).hexdigest()==hashes[name]
(out/'evidence.json').write_text(json.dumps(dict(baseline_metrics=baseline,after_metrics=metrics,protected_unchanged=protected),indent=2),encoding='utf-8')
from PyQt6.QtGui import QImage,QPainter
from PyQt6.QtCore import Qt
compare=out/'comparison';compare.mkdir(exist_ok=True)
for before in (out/'before').glob('*.png'):
    a,b=QImage(str(before)),QImage(str(out/'after'/before.name));assert a.size()==b.size()
    shot=QImage(a.width()*2,a.height(),QImage.Format.Format_RGB32);shot.fill(0);p=QPainter(shot);p.drawImage(0,0,a);p.drawImage(a.width(),0,b);p.end();shot.save(str(compare/before.name))
print('P2:17 tests,7 pairs,same metrics,protected core unchanged',flush=True)
