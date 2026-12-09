#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdint.h>
#include <time.h>

typedef struct { double min_x,min_y,min_z,max_x,max_y,max_z; } Aabb;
typedef struct { double x,y,z; } CellSize;
static int64_t cell_of(double v,double s){ return (int64_t)floor(v/s); }
static int intersects(const Aabb*a,const Aabb*b){
  return a->min_x<=b->max_x&&b->min_x<=a->max_x&&a->min_y<=b->max_y&&b->min_y<=a->max_y&&a->min_z<=b->max_z&&b->min_z<=a->max_z; }
static Aabb rb(const double*b,int i){ Aabb r={b[i*6],b[i*6+1],b[i*6+2],b[i*6+3],b[i*6+4],b[i*6+5]}; return r; }

static int old_way(const double*bx,int n,const CellSize*c,int32_t*out,int ol){
  int64_t sx=0,sy=0,sz=0;
  for(int i=0;i<n;i++){Aabb b=rb(bx,i);int64_t a=cell_of(b.max_x,c->x)-cell_of(b.min_x,c->x);if(a>sx)sx=a;
    a=cell_of(b.max_y,c->y)-cell_of(b.min_y,c->y);if(a>sy)sy=a;a=cell_of(b.max_z,c->z)-cell_of(b.min_z,c->z);if(a>sz)sz=a;}
  int w=0;
  for(int i=0;i<n;i++){Aabb a=rb(bx,i);
    int64_t mcx=cell_of(a.min_x,c->x)-sx,Mcx=cell_of(a.max_x,c->x)+sx;
    int64_t mcy=cell_of(a.min_y,c->y)-sy,Mcy=cell_of(a.max_y,c->y)+sy;
    int64_t mcz=cell_of(a.min_z,c->z)-sz,Mcz=cell_of(a.max_z,c->z)+sz;
    for(int j=i+1;j<n;j++){Aabb b=rb(bx,j);
      if(cell_of(b.min_x,c->x)>Mcx)continue; if(cell_of(b.max_x,c->x)<mcx)continue;
      if(cell_of(b.min_y,c->y)>Mcy)continue; if(cell_of(b.max_y,c->y)<mcy)continue;
      if(cell_of(b.min_z,c->z)>Mcz)continue; if(cell_of(b.max_z,c->z)<mcz)continue;
      if(intersects(&a,&b)){ if(w+1>=ol)return -9; out[w]=i;out[w+1]=j;w+=2;}}}
  return w/2;
}
static int new_way(const double*bx,int n,const CellSize*c,int32_t*out,int ol,int64_t*lo,int64_t*hi){
  int64_t sx=0,sy=0,sz=0;
  for(int i=0;i<n;i++){Aabb b=rb(bx,i);int64_t a=cell_of(b.max_x,c->x)-cell_of(b.min_x,c->x);if(a>sx)sx=a;
    a=cell_of(b.max_y,c->y)-cell_of(b.min_y,c->y);if(a>sy)sy=a;a=cell_of(b.max_z,c->z)-cell_of(b.min_z,c->z);if(a>sz)sz=a;}
  for(int j=0;j<n;j++){Aabb b=rb(bx,j);
    lo[j*3]=cell_of(b.min_x,c->x);lo[j*3+1]=cell_of(b.min_y,c->y);lo[j*3+2]=cell_of(b.min_z,c->z);
    hi[j*3]=cell_of(b.max_x,c->x);hi[j*3+1]=cell_of(b.max_y,c->y);hi[j*3+2]=cell_of(b.max_z,c->z);}
  int w=0;
  for(int i=0;i<n;i++){
    int64_t mcx=lo[i*3]-sx,Mcx=hi[i*3]+sx;
    int64_t mcy=lo[i*3+1]-sy,Mcy=hi[i*3+1]+sy;
    int64_t mcz=lo[i*3+2]-sz,Mcz=hi[i*3+2]+sz;
    for(int j=i+1;j<n;j++){
      if(lo[j*3]>Mcx)continue; if(hi[j*3]<mcx)continue;
      if(lo[j*3+1]>Mcy)continue; if(hi[j*3+1]<mcy)continue;
      if(lo[j*3+2]>Mcz)continue; if(hi[j*3+2]<mcz)continue;
      Aabb a=rb(bx,i),b=rb(bx,j);
      if(intersects(&a,&b)){ if(w+1>=ol)return -9; out[w]=i;out[w+1]=j;w+=2;}}}
  return w/2;
}
static double now(void){ struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return t.tv_sec+t.tv_nsec/1e9; }

int main(void){
  srand(7);
  int sizes[]={64,200,500,1200};
  int reps=200;
  printf("%-6s %-14s %-14s %-9s %s\n","n","old (ms)","new (ms)","speedup","pairs");
  for(unsigned t=0;t<sizeof(sizes)/sizeof(sizes[0]);t++){
    int n=sizes[t];
    double*bx=malloc(n*6*sizeof(double));
    int32_t*o1=malloc(n*n*2*sizeof(int32_t)),*o2=malloc(n*n*2*sizeof(int32_t));
    int64_t*lo=malloc(n*3*sizeof(int64_t)),*hi=malloc(n*3*sizeof(int64_t));
    int degenerate = (n>=500);
    for(int i=0;i<n;i++){
      double x,y,z;
      if(degenerate){ x=0; y=0; z=0; } else { x=(rand()%100)/20.0; y=0; z=(rand()%100)/20.0; }
      double w=0.6,h=1.8,d=0.6;
      bx[i*6]=x;bx[i*6+1]=y;bx[i*6+2]=z;bx[i*6+3]=x+w;bx[i*6+4]=y+h;bx[i*6+5]=z+d; }
    CellSize c={3.0,1.8,3.0};
    double t0=now(); int p1=0;
    for(int r=0;r<reps;r++) p1=old_way(bx,n,&c,o1,n*n*2);
    double d1=now()-t0;
    double t1=now(); int p2=0;
    for(int r=0;r<reps;r++) p2=new_way(bx,n,&c,o2,n*n*2,lo,hi);
    double d2=now()-t1;
    printf("%-6d %-14.2f %-14.2f %-9.2fx %d/%d\n",n,d1*1000,d2*1000,d1/d2,p1,p2);
    free(bx);free(o1);free(o2);free(lo);free(hi);
  }
  return 0;
}
