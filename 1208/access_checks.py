"""Interactive component checks. No camera or personal profile needed."""
import sys
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
import cv2
import numpy as np
from PyQt6.QtWidgets import QApplication,QMessageBox
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt
from PyQt6 import sip
import access_1208 as a
import sharing_1208 as q
from recipes_1208 import encode,parse,apply_recipe


def check(w,out):
    def shot(widget,name):
        widget.show()
        QTest.qWait(180)
        assert widget.grab().save(str(out/(name+'.png')))
        print(name,widget.width(),widget.height(),flush=True)
    with TemporaryDirectory() as tmp,patch.object(a,'PROFILE',Path(tmp)/'profile'):
        s=a.Settings(w)
        shot(s,'settings')
        s.reject()
        pw=a.Password()
        for f in pw.inputs:
            f.setText('LayerLab-test-123')
        pw.check()
        fake=np.zeros(128,np.float32)
        fake[0]=1
        a.save(dict(pw.data,face=fake.tolist()))
        data=a.read_profile()
        assert data['face']==list(fake)
        p=a.Password(data)
        p.inputs[0].setText('wrong')
        p.check()
        assert not p.result()
        p=a.Password(data)
        p.inputs[0].setText('LayerLab-test-123')
        p.check()
        assert p.result()
        with patch.object(cv2,'VideoCapture') as camera:
            camera.return_value.isOpened.return_value=False
            for state,name in [(None,'enroll'),(data,'unlock')]:
                dialog=a.face_dialog(state)
                shot(dialog,name)
                assert not dialog.result()
                dialog.reject()
                assert a.Camera.active is None
            camera.return_value.isOpened.return_value=True
            camera.return_value.read.return_value=(True,np.zeros((480,640,3),np.uint8))
            d=a.face_dialog(data)
            d.show()
            QTest.qWait(200)
            shot(d,'camera_layout')
            d.action.click()
            QTest.qWait(360)
            assert not d.result()
            d.reject()
            assert a.Camera.active is None
        with patch.object(a,'unlock',return_value=True) as gate:
            w.privacy.lock()
            assert w.isVisible() and gate.called
        a.PROFILE.unlink()
        assert a.unlock()
    for bad in ['https://example.com','LL1:2:[1]','LL1:1:[NaN]','LL1:1:'+'0'*700]:
        try:
            parse(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    for i in [1,2]:
        w.receiving_recipe=True
        page=w.workspace.activate(i)
        w.receiving_recipe=False
        if i==2:
            page.kind.setCurrentIndex(7)
            page.first.setCurrentIndex(0)
            page.second.setCurrentIndex(1)
            page.center.setValue(54)
        else:
            page.count.setValue(4)
        text=encode(page,i)
        print(text,flush=True)
        share=q.Share(w,text)
        shot(share,'share'+str(i))
        path=out/f'LayerLab-{i}.png'
        assert share.image.save(str(path))
        share.reject()
        if i==2:
            page.center.setValue(38)
        else:
            page.count.setValue(2)
        w.workspace.activate(0)
        scan=q.Import(w)
        scan.show()
        QTest.qWait(160)
        if i==1:
            scan.resize(920,500)
        with patch.object(cv2,'VideoCapture') as device:
            device.return_value.isOpened.return_value=True
            device.return_value.get.return_value=-6
            scan.reader.start_camera()
            scan.reader.manual_exposure.setChecked(True)
            scan.reader.release_camera()
            device.return_value.set.assert_called_with(cv2.CAP_PROP_AUTO_EXPOSURE,1)
            device.return_value.release.assert_called_once()
            assert a.Camera.active is None
        scan.reader.process_image(q.read_image(path))
        assert scan.load.isEnabled(),scan.reader.payload.toPlainText()
        if i==2:
            other=q.read_image(out/'LayerLab-1.png')
            here=q.read_image(path)
            pair=np.concatenate([cv2.resize(x,(520,520),interpolation=cv2.INTER_NEAREST) for x in (other,here)],axis=1)
            scan.reader.process_image(pair)
            assert len(scan.reader.history)==2
            assert scan.reader.payload.toPlainText()==text
        shot(scan,'scan'+str(i))
        assert scan.load.isVisible() and scan.height()<=670
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
            scan.apply()
        assert scan.result() and not page.valid and page.job is None
        assert encode(page,i)==text
        broken=text.replace('[0,','[0,',1).replace(',1215,',',-9999,') if i==2 else text.replace('1215]', '-1]')
        try:
            apply_recipe(page,broken,i)
        except ValueError:
            assert encode(page,i)==text
        else:
            raise AssertionError('unexpected validation success')
        w.workspace.activate(0)
    print('PASS',flush=True)


if __name__=='__main__':
    from experience_1208 import ModelEditor
    from PyQt6.QtCore import QSettings
    app=QApplication([])
    out=Path(sys.argv[1])
    out.mkdir(parents=True,exist_ok=True)
    w=ModelEditor(settings=QSettings(str(out/'test.ini'),QSettings.Format.IniFormat))
    w._skip_discard_prompt=True
    w.show()
    w.viewport.Initialize()
    try:
        check(w,out)
    finally:
        w.close()
        sip.delete(w)
