import onnx,sys,os,numpy as np,onnxslim
from onnx import helper as h,numpy_helper as nh,TensorProto as T
W=os.path.abspath('work/models/weights/')+'/'; a,b,heads,depth=sys.argv[1],sys.argv[2],[x for x in sys.argv[3].split(',') if x],int(sys.argv[4]); types=set(sys.argv[5].split(',')) if len(sys.argv)>5 else set()
m=onnx.shape_inference.infer_shapes(onnxslim.slim(onnx.load(W+a))); g=m.graph
back={o:i for i,n in enumerate(g.node) for o in n.output}; full=set(); todo=heads
for _ in range(depth):
    nxt=[]
    for t in todo:
        if t in back and back[t] not in full: full.add(back[t]); nxt+=[x for x in g.node[back[t]].input]
    todo=nxt
full|={i for i,n in enumerate(g.node) if n.op_type in types}
if 'attention' in types:
    for i,n in enumerate(g.node):
        if n.op_type=='Softmax':
            j=i
            while True:
                full.add(j)
                if g.node[j].op_type=='MatMul': break
                j=next((back[x] for x in g.node[j].input if x in back),None)
                if j is None: break
kind={v.name:v.type.tensor_type.elem_type for v in [*g.value_info,*g.input,*g.output]}; ini={x.name:x for x in g.initializer}; kind.update({k:x.data_type for k,x in ini.items()})
for n in g.node:
    if n.op_type=='Constant':
        for t in n.attribute:
            if t.name=='value': kind[n.output[0]]=t.t.data_type; 
half=lambda x: nh.from_array(np.clip(nh.to_array(x),-65504,65504).astype(np.float16),x.name)
new=[]; made={}; F32={('Resize',1),('Resize',2)}
ins={i.name for i in g.input}; outs={o.name for o in g.output}
def cast(x,to):
    k=(x,to)
    if k not in made: made[k]=f'{x}__{to}'; new.append(h.make_node('Cast',[x],[made[k]],to=to))
    return made[k]
state={i.name:(T.FLOAT if i.type.tensor_type.elem_type==T.FLOAT else 0) for i in g.input}
for i,n in enumerate(g.node):
    c=onnx.NodeProto(); c.CopyFrom(n); want=T.FLOAT if i in full else T.FLOAT16
    if n.op_type in ('Constant','ConstantOfShape'): new.append(c); state[n.output[0]]=T.FLOAT if kind.get(n.output[0])==T.FLOAT or any(t.name=='value' and t.t.data_type==T.FLOAT for t in n.attribute) else 0; continue
    for j,x in enumerate(n.input):
        if not x: continue
        s=state.get(x,T.FLOAT if x in ini and ini[x].data_type==T.FLOAT else 0)
        w=T.FLOAT if (n.op_type,j) in F32 else want
        if s and s!=w: c.input[j]=cast(x,w)
    if n.op_type=='Cast':
        for t in c.attribute:
            if t.name=='to' and t.i==T.FLOAT: t.i=want
    for o in n.output:
        fl=kind[o]==T.FLOAT if o in kind else n.op_type not in ('Shape','ArgMax','Equal','Greater','Less','Size','NonZero') and (n.op_type!='Cast' or c.attribute[0].i in (1,10)) and any(state.get(x,T.FLOAT if x in ini and ini[x].data_type==T.FLOAT else 0) for x in n.input[:1 if n.op_type in ('Gather','Reshape','Slice') else 9]); state[o]=want if fl else 0
        if o in outs and fl and want!=T.FLOAT:
            c.output[list(c.output).index(o)]=o+'__h'; state[o+'__h']=want
    new.append(c)
    for o in n.output:
        if o in outs and state[o]==T.FLOAT16: new.append(h.make_node('Cast',[o+'__h'],[o],to=T.FLOAT)); made[(o,T.FLOAT16)]=o+'__h'; state[o]=T.FLOAT
for k,n in enumerate(new): n.name=f'n{k}'
del g.node[:]; g.node.extend(new); del g.value_info[:]
fold={}
for n in list(g.node):
    if n.op_type=='Cast' and n.input[0] in ini and n.attribute[0].i==T.FLOAT16: x=half(ini[n.input[0]]); x.name=n.output[0]; g.initializer.append(x); g.node.remove(n)
used={x for n in g.node for x in n.input}
for x in list(g.initializer):
    if x.name not in used: g.initializer.remove(x)
onnx.checker.check_model(m); onnx.save(m,W+b); print(b,len(g.node),len(full),round(os.path.getsize(W+b)/1e6,1))
