"""Visible acceptance run of the same application; no substitute geometry or slicer."""
from pathlib import Path
import sys,os,json,traceback,hashlib
from unittest.mock import patch
import numpy as np
from PyQt6.QtWidgets import QApplication,QFileDialog,QMessageBox
from PyQt6.QtCore import QTimer,QPoint,QRect
from PyQt6.QtGui import QImage,QPainter
from PyQt6.QtTest import QTest
import vtk
from vtk.util.numpy_support import vtk_to_numpy

def main():
    from experience_1208 import ModelEditor,LIBRARY,ExampleLibrary
    from material_library_1208 import MATERIALS,MaterialLibrary,HERE
    import mesh_tools_1208 as g
    out=Path(sys.argv[sys.argv.index('--acceptance-dir')+1]).resolve();out.mkdir(parents=True,exist_ok=True)
    os.environ['LAYERLAB_SETTINGS_FILE']=str(out/'preferences.ini')
    if '--no-prusa' in sys.argv:os.environ['LAYERLAB_PRUSA_EXE']=str(out/'missing-slicer.exe')
    app=QApplication([]);w=ModelEditor();w._skip_discard_prompt=True;w.resize(1440,900);w.show();w.viewport.Initialize()
    report=dict(frozen=bool(getattr(sys,'frozen',False)),executable=sys.executable,sys_path=sys.path.copy(),cwd=str(Path.cwd()),python=sys.version,checks={})
    def screenshot(name):
        QTest.qWait(280);w.render_window.Render();r=vtk.vtkWindowToImageFilter();r.SetInput(w.render_window);r.ReadFrontBufferOff();r.Update()
        x,y,_=r.GetOutput().GetDimensions();pixels=np.flipud(vtk_to_numpy(r.GetOutput().GetPointData().GetScalars()).reshape(y,x,-1)).copy()
        frame=QImage(pixels.data,x,y,pixels.strides[0],QImage.Format.Format_RGB888).copy();shot=w.grab();p=QPainter(shot)
        p.drawImage(QRect(w.viewport.mapTo(w,QPoint()),w.viewport.size()),frame);p.end();shot.save(str(out/(name+'.png')))
    def finish():w.edit_future.result(timeout=45);w.finish_job();w.auto_preview.setChecked(False)
    def run():
        try:
            assert 'torch' not in sys.modules and 'transformers' not in sys.modules
            report['checks']['startup_without_ai']=True
            before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in LIBRARY.glob('*/*.meshwork')}
            for p in before:
                assert w.open_test_model(p) and w.project_path is None and w.sources['A'] is not None
            assert len(before)==6
            report['checks']['six_templates']=True
            dialog=ExampleLibrary(w);dialog.setStyleSheet(w.styleSheet());dialog.show();QTest.qWait(250)
            assert dialog.list.columns==2
            from PyQt6.QtCore import Qt
            layouts=[]
            for width,expected in ((480,1),(820,2),(1120,3)):
                dialog.resize(width,650);QTest.qWait(120);assert dialog.list.columns==expected
                layouts.append([width,dialog.list.columns])
            dialog.resize(820,650);QTest.qWait(120);dialog.list.setCurrentRow(0);dialog.list.setFocus()
            QTest.keyClick(dialog.list,Qt.Key.Key_Right);assert dialog.list.currentRow()==1
            report['checks']['responsive_gallery_keyboard']=layouts
            dialog.grab().save(str(out/'example_library.png'));dialog.close()
            # Independent image resources are all decoded by the real importer.
            for filename,_,_ in MATERIALS:w.load_image(HERE/'assets/materials'/filename);assert w.image is not None
            report['checks']['materials_decoded']=len(MATERIALS)
            material=MaterialLibrary(w);material.setStyleSheet(w.styleSheet());material.show();QTest.qWait(200)
            material.grab().save(str(out/'material_library.png'))
            material.list.setCurrentRow(len(MATERIALS)-1);material.open_selected()
            assert w.image_path.name=='face_depth.png' and w.mode.currentIndex()==1
            assert not Path(w.experience.directory()).resolve().is_relative_to(HERE.resolve())
            report['checks']['material_picker_import']=True
            report['checks']['user_output_directory_outside_resources']=True
            w.mount_demo();finish();w.active.setCurrentIndex(0)
            w.fields['scale'][0].setValue(1.1);assert np.isclose(w.current_world('A').extents[0],66)
            w.reset_transform();w.counts[0].setValue(2);w.counts[1].setValue(1);w.counts[2].setValue(1)
            w.run_array();finish();assert w.result.is_volume
            report['checks']['transform_array']=True
            w.mount_demo();finish();screenshot('boolean')
            path=out/'中文 空格 加工结果.stl'
            class Dialog(QFileDialog):
                def exec(self):return 1
                def selectedFiles(self):return [str(path)]
            with patch('editor_base_1208.QFileDialog',Dialog):w.save_mesh(True)
            mesh=g.read_mesh(path);assert mesh.is_volume and np.isclose(mesh.volume,w.result.volume)
            w.load_slot('A',path);assert w.sources['A'] is not None
            w.mount_demo();finish()
            project=out/'中文 空格 工程.meshwork'
            with patch('experience_1208.QFileDialog.getSaveFileName',return_value=(str(project),'')):assert w.save_project(True)
            assert w.load_project(project) and w.result.is_volume
            report['checks']['unicode_stl_project']=True
            w.send_to_slicer();w.generate_support()
            if '--no-prusa' in sys.argv:
                assert not w.prusa_available and w.future is None and not w.layers
                report['checks']['missing_prusa_degrades']=True
            else:
                assert w.prusa_available and w.future is not None
                w.future.result(timeout=120);w.poll_support()
                assert len(w.layers)==27 and w.layer_ends[-1]==6325
                w.tabs.setCurrentWidget(w.playback_panel);w.seek_layer(13);assert w.layer_number.value()==13
                w.toggle_playback();assert w.play_timer.isActive();QTest.qWait(80);w.pause_print();screenshot('print_preview')
                report['checks']['real_prusa']=dict(version=w.runtime_prusa[1],layers=len(w.layers),segments=w.layer_ends[-1])
            import cv2
            values=np.tile(np.linspace(0,255,64,dtype=np.uint8),(64,1));ok,png=cv2.imencode('.png',values);assert ok
            image=out/'灰度 高度图.png';image.write_bytes(png.tobytes());w.load_image(image);w.mode.setCurrentIndex(1)
            w.generate_relief();w.relief_future.result(timeout=60);w.finish_relief();assert w.mapper.GetInput().GetNumberOfPolys()==159996
            w.tabs.setCurrentWidget(w.relief_panel)
            for name,palette in (('relief_terrain','地形渐变'),('relief_blue_orange','蓝橙渐变')):
                assert w.color_mode.findText(palette)>=0
                w.color_mode.setCurrentText(palette)
                assert w.model_color_controls.isVisible() and w.mapper.GetScalarVisibility()
                assert w.tabs.currentWidget() is w.relief_panel
                screenshot(name)
            from PyQt6.QtWidgets import QToolBar
            quick=next(b for b in w.findChildren(QToolBar) if b.windowTitle()=='常用工具')
            for action in quick.actions():
                if action.text() in ('移','转','缩','阵'):
                    assert not action.isEnabled();action.trigger();assert w.tabs.currentWidget() is w.relief_panel
            report['checks']['relief_palette_and_toolbar_regression']=True
            screenshot('relief');report['checks']['gray_relief_without_ai']=True
            if getattr(sys,'frozen',False):
                w.mode.setCurrentIndex(0)
                with patch('experience_1208.QMessageBox.information') as info:w.generate_relief();info.assert_called_once()
                assert w.relief_future is None
                report['checks']['photo_depth_explicitly_unavailable']=True
            assert all(hashlib.sha256(p.read_bytes()).hexdigest()==sha for p,sha in before.items())
            w.experience.save_preferences();assert (out/'preferences.ini').is_file()
            report['checks']['settings_and_template_protection']=True
            report['opengl']=w.render_window.ReportCapabilities().splitlines()[:3]
            import time, trimesh
            def ready(lab):
                deadline=time.monotonic()+65
                while lab.job is not None and time.monotonic()<deadline:
                    QTest.qWait(60)
                QTest.qWait(300)
                assert lab.job is None and lab.valid, lab.hint.text()
            def capture(lab,name):
                view=lab.view
                window=view.GetRenderWindow()
                window.Render()
                filt=vtk.vtkWindowToImageFilter()
                filt.SetInput(window)
                filt.ReadFrontBufferOff()
                filt.Update()
                x,y,_=filt.GetOutput().GetDimensions()
                pixels=np.flipud(vtk_to_numpy(filt.GetOutput().GetPointData().GetScalars()).reshape(y,x,3)).copy()
                assert lab.window() is w and QApplication.activeModalWidget() is None
                shot=w.grab()
                painter=QPainter(shot)
                painter.drawImage(QRect(view.mapTo(w,QPoint()),view.size()),QImage(pixels.data,x,y,pixels.strides[0],QImage.Format.Format_RGB888))
                painter.end()
                assert shot.save(str(out/(name+'.png')))
            w.set_source('A',trimesh.creation.box([36,24,24]),'测试体')
            w.auto_preview.setChecked(False)
            screenshot('integrated')
            for graded in (False,True):
                lab=w.open_porous(graded)
                ready(lab)
                source,take,target,send=lab.bridge
                if not graded:
                    capture(lab,'periodic')
                source.setCurrentIndex(0)
                take.click()
                ready(lab)
                assert lab.shape.currentIndex()==(3 if graded else 2)
                if graded:
                    lab.preset(5)
                    ready(lab)
                    assert lab.rows[-1].alpha is not None
                    capture(lab,'gradient')
                assert send.isEnabled(),lab.hint.text()
                target.setCurrentIndex(1 if graded else 2)
                with patch('PyQt6.QtWidgets.QMessageBox.question',return_value=QMessageBox.StandardButton.Yes):
                    send.click()
                assert not lab.isVisible()
                if graded:
                    assert w.sources['B'].is_volume and w.names['B']=='梯度设计'
                    report['checks']['graded_faces']=len(w.sources['B'].faces)
                else:
                    assert w.tabs.currentWidget() is w.settings_panel
                    report['checks']['periodic_to_slice']=True
            w.workspace.discard_sessions()
            QTest.qWait(200)
            import access_checks
            access_checks.check(w,out)
            report['checks']['qr_roundtrip_and_simulated_camera']=True
            report['passed']=True;w.close();code=0
        except Exception:
            report['passed']=False;report['error']=traceback.format_exc();w.close();code=1
        (out/'acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');app.exit(code)
    QTimer.singleShot(200,run)
    try:
        return app.exec()
    finally:
        # Release child OpenGL views while QApplication and its native backend exist.
        from PyQt6 import sip
        if not sip.isdeleted(w):
            sip.delete(w)
