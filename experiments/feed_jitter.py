import cv2,numpy as np,sys
c=cv2.VideoCapture(sys.argv[1]); F=[]
while 1:
    ok,f=c.read()
    if not ok: break
    F.append(cv2.cvtColor(f,cv2.COLOR_BGR2GRAY).astype(np.float32))
F=np.array(F); n,H,W=F.shape; ref=np.median(F[::4],axis=0)
gx=cv2.Sobel(ref,cv2.CV_32F,1,0,ksize=3)/8; gy=cv2.Sobel(ref,cv2.CV_32F,0,1,ksize=3)/8
def shift(d,g,ax):   # least squares with a brightness offset removed
    g0=g-g.mean(ax,keepdims=True); d0=d-d.mean(ax,keepdims=True); return -(d0*g0).sum(ax)/((g0*g0).sum(ax)+1e-6)
rows=slice(20,235)     # wall, poster, projection: nobody there
dx=np.array([shift((f-ref)[rows],gx[rows],1) for f in F])          # per line, pixels
whole=np.median(dx,1); rel=dx-whole[:,None]
dy=np.array([shift((f-ref)[rows].ravel(),gy[rows].ravel(),0) for f in F])
print('frames',n); print('whole picture sideways: sd %.2f px, max %.2f'%(whole.std(),np.abs(whole).max()))
print('whole picture up/down: sd %.2f px, max %.2f'%(dy.std(),np.abs(dy).max()))
print('single lines sideways vs the rest: sd %.2f px, 99%% %.2f, max %.2f'%(rel.std(),np.percentile(np.abs(rel),99),np.abs(rel).max()))
print('neighbouring lines alike (corr, 1/2/8 apart):',[round(float(np.corrcoef(rel[:,:-k].ravel(),rel[:,k:].ravel())[0,1]),2) for k in(1,2,8)])
