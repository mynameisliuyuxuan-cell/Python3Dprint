import check_lab as test
import psutil,time
from tpms_lab import QApplication,Lab,STYLE

app = QApplication([])
app.setStyle('Fusion')
app.setStyleSheet(STYLE)
test.window = w = Lab()
w.show()
w.spin.setChecked(False)
test.wait()
w.count.setValue(20)
w.wall.setCurrentIndex(1)
w.mm.setChecked(True)
assert w.unit.value()==2.4 and w.res.value()==240
w.quality.setCurrentIndex(2)
w.res.setValue(80)
w.generate()
assert w.job is None
w.quality.setCurrentIndex(0)
start = time.monotonic()
w.generate()
test.wait()
m = w.rows[0][1]
print('seconds',time.monotonic()-start,'faces',len(m.faces),'bad',m.bad,'flat',m.flat,'volume',m.volume,flush=True)
test.verify('dense')
print('peak MiB',psutil.Process().memory_info().peak_wset/2**20)
w.close()
