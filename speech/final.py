import sys,glob,json,numpy as np,torch
from score import wil,report
import score,re
seed=sys.argv[1];sys.argv=["train.py",seed,"0","1"];src=open("train.py").read();a,b=src.split("A=torch.tensor(np.stack");exec(a);exec("class B"+src.split("class B",1)[1].split("if __name__")[0])
M=Net(7);M.load_state_dict(torch.load(f"cmd{seed}.pt"));M.eval()
def prob(Z):
    Z=torch.tensor(np.stack([fix(x) for x in Z]))
    with torch.inference_mode():return torch.cat([M(Z[k:k+256]) for k in range(0,len(Z),256)]).softmax(1).numpy()
# confidence cut-off chosen on validation speakers only
v=np.load(f"val{seed}.npz",allow_pickle=True);p,y=v["p"],v["y"];cut=None
for c in np.arange(.3,.99,.01):
    acc=(p.argmax(1)<6)&(p.max(1)>=c)
    if acc.any() and (p.argmax(1)==y)[acc].mean()>=.985:cut=float(c);break
cut=cut or .9;print("cut-off",round(cut,2))
z=[np.load(f,allow_pickle=True) for f in sorted(glob.glob("te/*.npz"))];X=[x for q in z for x in q["X"]];G=lambda k:np.concatenate([q[k] for q in z])
y=np.array([K.index(m) for m in G("M")]);ph=G("P");W=G("W");T=G("T");P=prob(X);h=P.argmax(1);ok=P.max(1)>=cut;np.savez("final.npz",P=P,y=y,ph=ph,W=W,T=T)
print(len(y),"clips",len(set(W)),"speakers")
for s,n in((0,"clear"),(1,"phone")):
    q=ph==s;print("\n##",n)
    for k in range(6):
        i=q&(y==k);print(f"{K[k]:8} n={i.sum():4} right {100*(h==y)[i].mean():.1f}%  accepted&right {100*((h==y)&ok)[i].mean():.1f}%  asked again {100*(~ok|(h==6))[i].mean():.1f}%  accepted&WRONG {100*(ok&(h!=y)&(h!=6))[i].mean():.2f}% ({(ok&(h!=y)&(h!=6))[i].sum()})")
    i=q&(y<6);print("all commands right",round(100*(h==y)[i].mean(),1),wil((h==y)[i].sum(),i.sum()))
    i=q&(y<2);print("yes/no right",round(100*(h==y)[i].mean(),1),wil((h==y)[i].sum(),i.sum()),"swaps accepted",(ok&(h<2)&(h!=y))[i].sum(),"of",i.sum())
    for l,m in(("other, phrases it trained on",~np.isin(T,list(hid))),("other, phrases never heard",np.isin(T,list(hid)))):
        i=q&(y==6)&m;f=ok&(h<6);print(l,"n",i.sum(),"taken as a command",round(100*f[i].mean(),2),"%  as YES",round(100*(f&(h==0))[i].mean(),2),"%")
    w=[(h==y)[q&(y<6)&(W==u)].mean() for u in set(W) if (q&(y<6)&(W==u)).sum()>=6];print("speakers",len(w),"worst tenth",round(100*np.percentile(w,10)),"% below 80%:",sum(x<.8 for x in w))
i=(y==6)&np.isin(T,list(hid))&ok&(h<6)
import collections;print(collections.Counter((t,K[a]) for t,a in zip(T[i],h[i])).most_common(12))
