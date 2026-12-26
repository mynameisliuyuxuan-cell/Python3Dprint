"""LayerLab QR v1. Only a bounded, ordered set of numeric design controls."""
import json
from math import isfinite
from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtWidgets import QComboBox, QCheckBox

FIELDS = {
    1: 'shape mode kind wall scale size count low gradient high shell mm bottom top quality res diameter density weave rounds seed',
    2: 'shape kind first second mix_axis center width_pct smooth alpha_color pitch n seed compare precise clean mode lo hi rev curve power euclidean stretch inverse target analyse dims vec knots'
}
TITLES = {1:'周期多孔',2:'梯度多孔'}


def controls(page, index):
    for name in FIELDS[index].split():
        w = getattr(page, name)
        if name in ('dims','vec','knots'):
            yield from w
        else:
            yield w


def read(w):
    if isinstance(w, QComboBox):
        return w.currentIndex()
    if isinstance(w, QCheckBox):
        return int(w.isChecked())
    v = w.value()
    return int(v) if int(v)==v else v


def encode(page, index):
    if page.job is not None:
        raise ValueError('请等待当前计算完成。')
    if index==2 and page.brushes:
        raise ValueError('局部画笔依赖具体模型，无法用参数码复现。请导出 STL。')
    values = [read(w) for w in controls(page,index)]
    text = 'LL1:'+str(index)+':'+json.dumps(values,separators=(',',':'),allow_nan=False)
    parse(text)
    return text


def parse(text):
    if len(text)>640 or text[:6] not in ('LL1:1:', 'LL1:2:'):
        raise ValueError('仅接受 LayerLab 参数码')
    index=int(text[4])
    try:
        data=json.loads(text[6:])
    except (ValueError, RecursionError):
        raise ValueError('参数码格式错误') from None
    count = len(FIELDS[index].split()) + (8 if index==2 else 0)
    if type(data)!=list or len(data)!=count or any(
            type(x) not in (int,float) or abs(x)>999999 or not isfinite(x) for x in data):
        raise ValueError('参数不完整或包含非法数值')
    if data[0]==(2 if index==1 else 3):
        raise ValueError('自定义外形需要单独的模型文件，请使用内置范围分享。')
    if index==1:
        if not (1<=data[6]<=20 and 40<=data[15]<=240 and 0<=data[2]<=4 and 0<=data[0]<=1):
            raise ValueError('周期码限 20 个周期、240 格及内置范围。')
    elif not (48<=data[10]<=200 and 0<=data[0]<=6 and 0<=data[1]<=7 and
              0<=data[2]<=2 and 0<=data[3]<=2 and 1<=data[9]<=500 and
              all(2<=v<=1000 for v in data[26:29]) and max(data[26:29])/data[9]<=40):
        raise ValueError('梯度参数超出范围，分享上限为 200 格、长边 40 个波长。')
    for i in ([0,1,2,3] if index==1 else [0,1,2,3,4]):
        if type(data[i])!=int:
            raise ValueError('选项编号错误')
    return index,data


def describe(text):
    i,v=parse(text)
    kinds=['P','G','D','P → G']
    if i==1:
        shape=['立方体','折纸猫'][v[0]]
        mode=['六种对照','单结构','柱壁对照','零厚度','镂空']
        if not 0<=v[1]<len(mode) or not 0<=v[3]<=1:
            raise ValueError('无效类型')
        kind=(kinds+['旋节型'])[v[2]] if v[1] else 'P / G / D'
        side=f'{v[5]} mm' if not v[0] or v[4] else '原始尺寸'
        return f'周期多孔    /    {kind}\n{shape}  ·  {mode[v[1]]}\n长边  {side}      周期  {v[6]}\n采样  {v[15]} 格'
    kind=(kinds+['G → D','P → G → D','旋节型','双结构'])[v[1]]
    if v[1]==7:
        kind=kinds[v[2]]+' → '+kinds[v[3]]
    shape=['长方体','球体','折纸猫','','矩形圆环','椭圆圆环','展开条带'][v[0]]
    detail=f'过渡中心  {v[5]}%     宽度  {v[6]}%' if v[1]==7 else f'起点壁厚  {v[16]} mm'
    return f'梯度多孔    /    {kind}\n{shape}  ·  波长 {v[9]} mm\n{detail}\n采样  {v[10]} 格'


def apply_recipe(page, text, index):
    idx,values=parse(text)
    if idx!=index or page.job is not None:
        raise ValueError('工作区不匹配或计算尚未完成。')
    widgets=list(controls(page,index))
    for w,x in zip(widgets,values,strict=True):
        if isinstance(w,(QComboBox,QCheckBox)):
            ok=type(x)==int and 0<=x<(w.count() if isinstance(w,QComboBox) else 2)
        else:
            ok=w.minimum()<=x<=w.maximum() and round(x,w.decimals())==x
        if not ok:
            raise ValueError('选项或数值不在当前版本的允许范围内。')
    if index==1 and values[6]>8 and values[1]!=1:
        raise ValueError('超过 8 周期需单结构。')
    blocks=[QSignalBlocker(w) for w in widgets]
    try:
        for w,x in zip(widgets,values):
            if isinstance(w,QComboBox):
                w.setCurrentIndex(x)
            elif isinstance(w,QCheckBox):
                w.setChecked(bool(x))
            else:
                w.setValue(x)
    finally:
        for block in blocks:
            block.unblock()
    if index==2:
        page.clear(reset=True)
        page.tabs.setCurrentIndex(0)
        page.editor.update()
    page.dirty()
    page.status.setText('参数已载入 · 当前画面未更新，请检查参数后生成')
