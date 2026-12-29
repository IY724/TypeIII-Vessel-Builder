# -*- coding: utf-8 -*-
"""DXF → DWG 转换（本机 AutoCAD COM；需要已安装 AutoCAD）。

运行：python -I tests/export_dwg.py <dxf路径> [dwg输出路径]
复用当前 AutoCAD 实例或由 COM 启动。通过文档接口打开、保存及回读 DWG。
"""
import json
import os
import sys
import time
import traceback


def connect_acad():
    import pythoncom
    import win32com.client

    try:
        return win32com.client.GetActiveObject("AutoCAD.Application")
    except pythoncom.com_error:
        return win32com.client.Dispatch("AutoCAD.Application")


def cad_call(operation):
    import pythoncom

    deadline = time.monotonic() + 30.0
    while True:
        try:
            return operation()
        except pythoncom.com_error as exc:
            # AutoCAD can reject calls while a document open or SaveAs finishes.
            if exc.hresult not in (-2147418111, -2147417846) or time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


def close_document(doc):
    failed = sys.exc_info()[0] is not None
    try:
        cad_call(lambda: doc.Close(False))
    except Exception as exc:
        if not failed:
            raise
        print('AutoCAD 文档关闭未完成：%s' % exc, file=sys.stderr)


def main():
    if len(sys.argv) < 2:
        print('用法：python -I tests/export_dwg.py <dxf路径> [dwg输出路径]')
        return 2
    dxf = os.path.abspath(sys.argv[1])
    dwg = (os.path.abspath(sys.argv[2]) if len(sys.argv) > 2
           else os.path.splitext(dxf)[0] + '.dwg')
    if not os.path.isfile(dxf):
        print('DXF 不存在：%s' % dxf)
        return 2
    if os.path.exists(dwg):
        raise FileExistsError('DWG 输出文件已存在：%s' % dwg)

    acad = connect_acad()
    # 注意：这里绝不能调 doc.SendCommand("_.ZOOM _E")——COM 的 SendCommand 是
    # 同步的，文档不在前台激活时会永久阻塞（铺层插件实测挂死 40 分钟）。
    parent = os.path.dirname(dwg)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    doc = cad_call(lambda: acad.Documents.Open(dxf, True))
    try:
        count = cad_call(lambda: doc.ModelSpace.Count)
        cad_call(lambda: doc.SaveAs(dwg))
    finally:
        close_document(doc)
    if not count or not os.path.isfile(dwg) or not os.path.getsize(dwg):
        raise RuntimeError('DWG 输出为空')
    reopened = cad_call(lambda: acad.Documents.Open(dwg, True))
    try:
        readback_count = cad_call(lambda: reopened.ModelSpace.Count)
        if readback_count != count:
            raise RuntimeError('DWG 回读实体数 %d 与原 DXF %d 不同' % (readback_count, count))
    finally:
        close_document(reopened)
    result = {'status': 'OK', 'dxf': dxf, 'dwg': dwg,
              'dwgBytes': os.path.getsize(dwg), 'entities': readback_count}
    with open(os.path.splitext(dwg)[0] + '_dwg_result.json', 'w') as fh:
        json.dump(result, fh, indent=2)
        fh.write('\n')
    print('DWG OK -> %s (%d bytes, %d entities)' % (dwg, result['dwgBytes'], readback_count))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
