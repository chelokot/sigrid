import sys,os,torch,numpy as np
R=os.path.abspath('work/models/')+'/'; sys.path.insert(0,R+'FAH')
import importlib.util,pickle
sp=importlib.util.spec_from_file_location('yolo',R+'FAH/fah/yolo.py'); y=importlib.util.module_from_spec(sp); sp.loader.exec_module(y)
OK={'collections':{'OrderedDict'},'torch':{'FloatStorage','HalfStorage','LongStorage','Size'},'torch._utils':{'_rebuild_parameter','_rebuild_tensor_v2'}}
class Strict(y._Unpickler):
    def find_class(s,m,n):
        if m.startswith('ultralytics.'): return super().find_class(m,n)
        if m=='__builtin__' and n=='set': return set
        if n in OK.get(m,()) or (m.startswith('torch.nn.modules.') and n[0].isupper()): return super().find_class(m,n)
        raise pickle.UnpicklingError(f'{m}.{n}')
y._PICKLE.Unpickler=Strict
net=y.load_yolo(R+'weights/shared_detector.pt'); net.head.export=True; net.head.coef_branch=None; print(net.names)
class D(torch.nn.Module):
    def __init__(s): super().__init__(); s.n=net
    def forward(s,x):
        h=s.n.head; f={}; v=x.permute(0,3,1,2).float()/255
        for m in s.n.layers:
            src=[m.f] if isinstance(m.f,int) else m.f; a=[v if j==-1 else f[j] for j in src]; a=a[0] if isinstance(m.f,int) else a
            if m is h: g,st=h.anchors(a); r=lambda b,w: torch.cat([b[k](a[k]).reshape(1,w,-1) for k in range(h.levels)],2); return torch.cat([h.decode(r(h.box_branch,4*h.bins),g,st),r(h.cls_branch,h.classes).sigmoid()],1)[0].T
            v=m(a); f[m.i]=v
x=(torch.rand(1,384,640,3)*255).byte(); d=D().eval()
with torch.no_grad():
    ref=d(x); torch.onnx.export(d,(x,),R+'weights/palms.onnx',input_names=['image'],output_names=['boxes'],opset_version=18,dynamo=False)
import onnxruntime as o; g=o.InferenceSession(R+'weights/palms.onnx',providers=['CPUExecutionProvider']).run(None,{'image':x.numpy()})[0]; print(g.shape,abs(g-ref.numpy()).max())
