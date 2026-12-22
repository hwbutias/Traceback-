import json,glob,re,unicodedata,difflib,math
C=json.load(open("clips.json"));T=[c for c in C if c["part"]=="test"];D=[c for c in C if c["part"]=="dev"]
def n(s):
    s=unicodedata.normalize("NFKD",s.lower().replace("’","").replace("'",""));s=re.sub(r"\(.*?\)","",s);s=s.replace("ɛ","e").replace("ɔ","o")
    return re.sub(r"[^a-z0-9]","",s)
P={"YES":["aane","ane","yiw","yew","mepaakyew aane","mepawokyew yiw"],"NO":["daabi","dabi","deebi","daabi daabi me pe se me to"],"FIVE":["meto credit 5 cedis","meto credit five cedis","meto credit cedis num"],"TEN":["mereye credit transfer 10 cedis","me pese me to credit 10 cedis","me pese me to credit ten cedis","mereye credit transfer ten cedis","me pese me to credit cedis du"],"BALANCE":["me sika no aka sen","me sika no aka ahe"],"HELP":["boa me","me hia wo mmoa"]}
ALL=[(k,n(p)) for k,v in P.items() for p in v]
O=[n(c["text"]) for c in D if c["m"]=="OTHER"]          # a few known phrases that are not commands
def read(t):
    t=n(t)
    if not t:return"OTHER",0
    s=sorted(((difflib.SequenceMatcher(None,t,p).ratio(),k) for k,p in ALL+[("OTHER",o) for o in O]),reverse=True);return s[0][1],s[0][0]
def wil(k,N):
    if not N:return"-"
    p=k/N;z=1.96;c=(p+z*z/2/N)/(1+z*z/N);h=z*math.sqrt(p*(1-p)/N+z*z/4/N/N)/(1+z*z/N);return f"{100*(c-h):.0f}-{100*(c+h):.0f}"
def cer(a,b):
    a,b=n(a),n(b);p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        q=[i]
        for j,y in enumerate(b,1):q.append(min(q[-1]+1,p[j]+1,p[j-1]+(x!=y)))
        p=q
    return p[-1],len(a)
def report(name,pred,txt=None):
    I=[c for c in T if c["id"] in pred];g=lambda ks:[c for c in I if c["m"] in ks]
    ok=lambda c:pred[c["id"]]==c["m"];r=[]
    for l,ks in(("yes/no",["YES","NO"]),("amount",["FIVE","TEN"]),("balance",["BALANCE"]),("help",["HELP"]),("all commands",["YES","NO","FIVE","TEN","BALANCE","HELP"])):
        x=g(ks);k=sum(map(ok,x));r.append(f"{l} {k}/{len(x)}={100*k/max(1,len(x)):.0f}% [{wil(k,len(x))}]")
    sw=sum((c["m"],pred[c["id"]]) in(("YES","NO"),("NO","YES")) for c in I);fa=[c for c in g(["OTHER"]) if pred[c["id"]] not in("OTHER","UNCLEAR")];wa=sum(c["m"] in("FIVE","TEN") and pred[c["id"]] in("FIVE","TEN") and not ok(c) for c in I)
    e=[cer(c["text"],txt[c["id"]]) for c in I] if txt else []
    print(f"\n{name}\n  "+"\n  ".join(r)+f"\n  yes<->no swaps {sw}, wrong amount {wa}, other heard as command {len(fa)}/{len(g(['OTHER']))}"+(f", CER {100*sum(a for a,_ in e)/sum(b for _,b in e):.0f}%" if e else ""))
if __name__=="__main__":
    for f in sorted(glob.glob("*.out.json")):
        o=json.load(open(f))
        for s in("","_ph"):
            t={c["id"]:o[c["id"]+s] for c in T if c["id"]+s in o};report(f[2:-9]+(" phone" if s else " clean"),{i:(lambda k,v:k if v>=.6 else"UNCLEAR")(*read(x)) for i,x in t.items()},t)
    for f in glob.glob("g_*.json"):
        o={k.replace("_ph",""):v for k,v in json.load(open(f)).items()}
        report(f,{i:({5:"FIVE",10:"TEN"}.get(v["amount_cedis"],"BADAMT") if v["meaning"]=="AMOUNT" else v["meaning"]) for i,v in o.items()},{i:v["transcript"] for i,v in o.items()})
        for c in [c for c in T if c["m"] in("YES","NO") and c["id"] in o][:14]:print("   ",c["text"][:22],"|",o[c["id"]]["transcript"],"|",o[c["id"]]["meaning"],o[c["id"]]["confidence"])
