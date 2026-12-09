#include <stdio.h>
#include <stdint.h>
#include <time.h>
#define N 2000
static uint64_t xor_ = 88172645463325252ULL;
static double rnd(void){xor_^=xor_<<13;xor_^=xor_>>7;xor_^=xor_<<17;return (double)((xor_>>11)&((1ULL<<53)-1))/(double)(1ULL<<53);}
static int hit(const double*b,int i,int j){
  int p=i*6,q=j*6;
  return b[p]<b[q+3]&&b[p+3]>b[q]&&b[p+1]<b[q+4]&&b[p+4]>b[q+1]&&b[p+2]<b[q+5]&&b[p+5]>b[q+2];
}
static int pairs(const double*b){int n=N,w=0;for(int i=0;i<n;i++)for(int j=i+1;j<n;j++)if(hit(b,i,j))w++;return w;}
int main(void){
  double flat[N*6];
  for(int i=0;i<N;i++){double cx=rnd()*60-30,cy=rnd()*10-2,cz=rnd()*60-30;
    flat[i*6]=cx-0.3;flat[i*6+1]=cy;flat[i*6+2]=cz-0.3;
    flat[i*6+3]=cx+0.3;flat[i*6+4]=cy+1.8;flat[i*6+5]=cz+0.3;}
  for(int w=0;w<50;w++)pairs(flat);
  struct timespec a,b; clock_gettime(CLOCK_MONOTONIC,&a);
  long sink=0; for(int r=0;r<200;r++) sink+=pairs(flat);
  clock_gettime(CLOCK_MONOTONIC,&b);
  long ns=((b.tv_sec-a.tv_sec)*1000000000L+(b.tv_nsec-a.tv_nsec))/200;
  printf("{\"n\":%d,\"ns_per_run\":%ld,\"pairs\":%ld}\n",N,ns,sink/200);
  return 0;
}
