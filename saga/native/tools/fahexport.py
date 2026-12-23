import sys,os,types,torch,importlib.util
R=os.path.abspath('work/models/')+'/'; sys.path.insert(0,R+'FAH')
from fah.student import StudentEncoder
from fah.models.modules.camera_embed import CameraEncoder
from fah.models.heads.keypoint_head import HandKeypointHead
from fah.models.heads.mask_head import HandVerifyHead
spec=importlib.util.spec_from_file_location('bc',R+'FAH/scripts/build_coreml.py'); bc=importlib.util.module_from_spec(spec); spec.loader.exec_module(bc)
ft=torch.load(R+'weights/fah-s_model.pt',map_location='cpu',weights_only=True); sd={k[6:]:v for k,v in ft['trainable'].items() if k.startswith('model.')}
enc=StudentEncoder(ft['student_name'],pretrained=False,size=ft['args']['student_size']); enc.load_state_dict({k[8:]:v for k,v in ft['trainable'].items() if k.startswith('encoder.')}); enc.eval()
sub=lambda p:{k[len(p)+1:]:v for k,v in sd.items() if k.startswith(p+'.')}
ce=CameraEncoder(1280,16); ce.load_state_dict(sub('ray_cond_emb_hand'))
kh=HandKeypointHead(img_dim=1280,surface_idx=[],pool=True,dense=sd['keypoint_head.dense'].tolist(),dim=64,stride=4 if 'keypoint_head.up.3.weight' in sd else 8,depth=True,vis=True,dense_vidx=sd['keypoint_head.dense_vidx'].tolist(),parts=sd['keypoint_head.part_emb'].shape[0],part_hr=True,part_depth=sum(1 for k in sd if k.startswith('keypoint_head.part_conv.') and k.endswith('.weight') and sd[k].dim()==4))
print(kh.load_state_dict(sub('keypoint_head'),strict=False)); vh=HandVerifyHead(); vh.load_state_dict(sub('verify_head'))
m=types.SimpleNamespace(ray_cond_emb_hand=ce,keypoint_head=kh.eval(),verify_head=vh.eval(),image_mean=torch.tensor([.485,.456,.406]).view(1,3,1,1),image_std=torch.tensor([.229,.224,.225]).view(1,3,1,1),
  prompt_encoder=types.SimpleNamespace(no_mask_embed=types.SimpleNamespace(weight=sd['prompt_encoder.no_mask_embed.weight'])),cfg=types.SimpleNamespace(MODEL=types.SimpleNamespace(PROMPT_ENCODER={'MASK_EMBED_TYPE':'v2'})))
net=bc.pose_net(types.SimpleNamespace(student=enc,model=m,input_size=[16*enc.grid]*2),True,True,False).eval()
class Hands(torch.nn.Module):
    def __init__(s): super().__init__(); s.n=net
    def forward(s,img,ray,cond): o=dict(zip(NAMES,s.n(img.permute(0,3,1,2).float()/255,ray,cond))); return tuple(o[k][:,:21] if k in('pt_uv','pt_xyz','pt_conf','pt_vis') else o[k] for k in OUT)
for q in net.modules():
    if hasattr(q,'fused_attn'): q.fused_attn=False
S=16*enc.grid; x=(torch.rand(2,S,S,3)*255).byte(); ray=torch.tensor([[.001,-.2,.001,-.1]]*2); cond=torch.zeros(2,3)
OUT=['pt_uv','pt_xyz','pt_conf','pt_vis','pt_depth','verify_logits']
with torch.no_grad():
    net(x.permute(0,3,1,2).float()/255,ray,cond); NAMES=net.outs; print(S,NAMES); h=Hands(); ref=h(x,ray,cond); print([tuple(r.shape) for r in ref])
    torch.onnx.export(h,(x,ray,cond),R+'weights/hands.onnx',input_names=['image','ray','cond'],output_names=OUT,opset_version=18,dynamo=False,dynamic_axes={k:{0:'n'} for k in ['image','ray','cond']+OUT})
import onnxruntime as o; g=o.InferenceSession(R+'weights/hands.onnx',providers=['CPUExecutionProvider']).run(None,{'image':x.numpy(),'ray':ray.numpy(),'cond':cond.numpy()})
print([float(abs(a-b.numpy()).max()) for a,b in zip(g,ref)],os.path.getsize(R+'weights/hands.onnx')/1e6)
