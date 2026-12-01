import json,os
O=os.environ.get('MAKEFUN_OUTPUT_DIR','/output')
m=lambda a:sorted(a)[len(a)//2]
def c(t,v):
 n=len(t)
 s=sorted(v)
 p=s[n//10]
 if s[n//2]>3*p:
  k=[i for i in range(n) if v[i]>=2*p]
  t=[t[i] for i in k]
  v=[v[i] for i in k]
  n=len(t)
 if n<15 or t[-1]-t[0]<14:
  return 'insufficient_data',None
 w=[sorted(v[max(0,i-2):i+3])[2] for i in range(n)]
 u=sorted(w)
 b=u[n//10] or 1
 a=[i for i in range(n) if w[i]>1.7*b]
 if len(a)>=4 and max(v)>=2.5*b and m(w[-5:])<1.5*b:
  return 'spike_recovery',t[a[0]]
 h=b*min(1.3,1+max(.1,1.5*(u[3*n//10]-b)/b))
 k=next((i for i in range(n) if min(w[i:i+51])>=h),None)
 if k is None:
  return 'no_change',None
 j=k
 while j>0 and w[j-1]>=1.05*b and w[j-1]<=0.99*w[j]:
  j-=1
 o=t[j]
 if n-k<7 or t[-1]-t[k]<14:
  return ('insufficient_data' if w[k]>=1.5*b else 'no_change'),None
 if m(w[-5:])/m(w[j+5:j+10])>1.25:
  return 'sustained_rise',o
 return 'step_stable',o
for f in os.listdir('/input'):
 d=eval(open('/input/'+f).read())
 l,o=c(*d.values())
 open(O+'/'+f[:-3]+'.out','w').write(json.dumps({'label':l,'onset_time':o}))
