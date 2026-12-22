import numpy as np,glob,torch,torch.nn as nn,random,time,json,sys
torch.set_num_threads(2);seed=int(sys.argv[1]);LIMIT=float(sys.argv[2]);torch.manual_seed(seed);r=random.Random(5)
K=["YES","NO","FIVE","TEN","BALANCE","HELP","OTHER"];X,Y,W,T=[],[],[],[]
for f in sorted(glob.glob("tr/*.npz")):
    z=np.load(f,allow_pickle=True);X+=list(z["X"]);Y+=list(z["Y"]);W+=list(z["W"]);T+=list(z["T"])
oth=sorted({t for t,y in zip(T,Y) if y=="OTHER"});r.shuffle(oth);hid=set(oth[:len(oth)//4])
sp=sorted(set(W));r.shuffle(sp);val=set(sp[:len(sp)//8]);L=300
def fix(x):
    x=x.astype("float32");x=(x-x.mean())/(x.std()+1e-5);o=np.full((L,40),x.min(),"float32");n=min(L,len(x));o[:n]=x[:n];return o
A=torch.tensor(np.stack([fix(x) for x in X]));y=torch.tensor([K.index(v) for v in Y])
tr=[i for i in range(len(Y)) if W[i] not in val and T[i] not in hid];va=[i for i in range(len(Y)) if W[i] in val]
class B(nn.Module):
    def __init__(s,a,b,d,st=1):
        super().__init__();s.c=nn.Sequential(nn.Conv1d(a,a,5,st,2*d,d,groups=a,bias=False),nn.Conv1d(a,b,1,bias=False),nn.BatchNorm1d(b),nn.ReLU(),nn.Dropout(.1));s.r=a==b and st==1
    def forward(s,x):return s.c(x)+(x if s.r else 0)
class Net(nn.Module):
    def __init__(s,k):
        super().__init__();s.i=nn.Sequential(nn.Conv1d(40,128,5,2,padding=2),nn.BatchNorm1d(128),nn.ReLU());s.b=nn.Sequential(*[B(128,128,1) for _ in range(2)],B(128,192,1,2),*[B(192,192,d) for d in(1,2,4,1,2)]);s.a=nn.Conv1d(192,1,1);s.o=nn.Sequential(nn.Dropout(.3),nn.Linear(576,k))
    def forward(s,x):
        h=s.b(s.i(x.transpose(1,2)));w=s.a(h).softmax(-1);m=(h*w).sum(-1);return s.o(torch.cat([m,h.mean(-1),h.amax(-1)],1))
if __name__=="__main__":
    print(len(tr),"train",len(va),"val",len(hid),"hidden phrases")
    c=torch.bincount(y[tr],minlength=7).float();P=(1/c.sqrt())[y[tr]];tr=torch.tensor(tr)
    M=Net(7);print(sum(p.numel() for p in M.parameters()),"params");bs=96;S=int(sys.argv[3]);o=torch.optim.AdamW(M.parameters(),3e-3,weight_decay=.02);sc=torch.optim.lr_scheduler.OneCycleLR(o,4e-3,total_steps=S);F=nn.CrossEntropyLoss(label_smoothing=.05);t=time.time()
    for s in range(S):
        i=tr[torch.multinomial(P,bs,True)];x=A[i].clone();x=torch.stack([torch.roll(v,random.randint(-12,12),0) for v in x])
        for q in x:
            a=random.randint(0,200);q[a:a+random.randint(0,20)]=0;a=random.randint(0,34);q[:,a:a+random.randint(0,6)]=0
        M.train();l=F(M(x+.1*torch.randn_like(x)),y[i]);o.zero_grad();l.backward();o.step();sc.step()
        if s%300==299 or s==S-1:
            M.eval()
            with torch.inference_mode():p=torch.cat([M(A[va[k:k+256]]) for k in range(0,len(va),256)]).softmax(1)
            yy=y[va];print(s+1,round(time.time()-t),"s loss",round(l.item(),3),"val per class",[round((p.argmax(1)[yy==k]==k).float().mean().item(),3) for k in range(7)],flush=True)
        if time.time()-t>LIMIT:break
    torch.save(M.state_dict(),f"cmd{seed}.pt");np.savez(f"val{seed}.npz",p=p.numpy(),y=yy.numpy(),t=[T[i] for i in va],hid=[T[i] in hid for i in va])
