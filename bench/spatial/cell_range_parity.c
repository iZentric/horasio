/* Old vs new cell-range strategy, same algorithm, same input.
 * Old: recompute cell_of for j on every (i,j) pair.
 * New: precompute per-box cell ranges into a reused scratch, read i64s inside.
 * If the outputs differ by even one pair, the refactor changed semantics. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdint.h>

typedef struct { double min_x, min_y, min_z, max_x, max_y, max_z; } Aabb;
typedef struct { double x, y, z; } CellSize;

static int64_t cell_of(double v, double s) { return (int64_t)floor(v / s); }
static int intersects(const Aabb *a, const Aabb *b) {
    return a->min_x <= b->max_x && b->min_x <= a->max_x
        && a->min_y <= b->max_y && b->min_y <= a->max_y
        && a->min_z <= b->max_z && b->min_z <= a->max_z;
}
static Aabb read_box(const double *b, int i) {
    const double *p = b + i*6;
    Aabb r = {p[0],p[1],p[2],p[3],p[4],p[5]};
    return r;
}

/* OLD: the shape the Rust had before this change. */
static int hashed_old(const double *bx, int n, const CellSize *c, int32_t *out, int out_len) {
    int64_t sx=0, sy=0, sz=0;
    for (int i=0;i<n;i++){ Aabb b=read_box(bx,i);
        int64_t a=cell_of(b.max_x,c->x)-cell_of(b.min_x,c->x); if(a>sx)sx=a;
        a=cell_of(b.max_y,c->y)-cell_of(b.min_y,c->y); if(a>sy)sy=a;
        a=cell_of(b.max_z,c->z)-cell_of(b.min_z,c->z); if(a>sz)sz=a; }
    int w=0;
    for (int i=0;i<n;i++){ Aabb a=read_box(bx,i);
        int64_t min_cx=cell_of(a.min_x,c->x)-sx, max_cx=cell_of(a.max_x,c->x)+sx;
        int64_t min_cy=cell_of(a.min_y,c->y)-sy, max_cy=cell_of(a.max_y,c->y)+sy;
        int64_t min_cz=cell_of(a.min_z,c->z)-sz, max_cz=cell_of(a.max_z,c->z)+sz;
        for (int j=i+1;j<n;j++){ Aabb b=read_box(bx,j);
            if (cell_of(b.min_x,c->x)>max_cx) continue;
            if (cell_of(b.max_x,c->x)<min_cx) continue;
            if (cell_of(b.min_y,c->y)>max_cy) continue;
            if (cell_of(b.max_y,c->y)<min_cy) continue;
            if (cell_of(b.min_z,c->z)>max_cz) continue;
            if (cell_of(b.max_z,c->z)<min_cz) continue;
            if (intersects(&a,&b)) { if (w+1>=out_len) return -9; out[w]=i; out[w+1]=j; w+=2; } } }
    return w/2;
}

/* NEW: precomputed ranges in a caller-owned scratch, which is what the Rust
 * does now. The scratch is passed in and reused, so no allocation happens. */
static int hashed_new(const double *bx, int n, const CellSize *c, int32_t *out, int out_len,
                      int64_t *lo, int64_t *hi) {
    int64_t sx=0, sy=0, sz=0;
    for (int i=0;i<n;i++){ Aabb b=read_box(bx,i);
        int64_t a=cell_of(b.max_x,c->x)-cell_of(b.min_x,c->x); if(a>sx)sx=a;
        a=cell_of(b.max_y,c->y)-cell_of(b.min_y,c->y); if(a>sy)sy=a;
        a=cell_of(b.max_z,c->z)-cell_of(b.min_z,c->z); if(a>sz)sz=a; }
    for (int j=0;j<n;j++){ Aabb b=read_box(bx,j);
        lo[j*3]=cell_of(b.min_x,c->x); lo[j*3+1]=cell_of(b.min_y,c->y); lo[j*3+2]=cell_of(b.min_z,c->z);
        hi[j*3]=cell_of(b.max_x,c->x); hi[j*3+1]=cell_of(b.max_y,c->y); hi[j*3+2]=cell_of(b.max_z,c->z); }
    int w=0;
    for (int i=0;i<n;i++){
        int64_t min_cx=lo[i*3]-sx, max_cx=hi[i*3]+sx;
        int64_t min_cy=lo[i*3+1]-sy, max_cy=hi[i*3+1]+sy;
        int64_t min_cz=lo[i*3+2]-sz, max_cz=hi[i*3+2]+sz;
        for (int j=i+1;j<n;j++){
            if (lo[j*3]>max_cx) continue;
            if (hi[j*3]<min_cx) continue;
            if (lo[j*3+1]>max_cy) continue;
            if (hi[j*3+1]<min_cy) continue;
            if (lo[j*3+2]>max_cz) continue;
            if (hi[j*3+2]<min_cz) continue;
            Aabb a=read_box(bx,i), b=read_box(bx,j);
            if (intersects(&a,&b)) { if (w+1>=out_len) return -9; out[w]=i; out[w+1]=j; w+=2; } } }
    return w/2;
}

int main(void) {
    srand(12345);
    int fails=0, cases=0;
    int sizes[] = {2,3,8,64,200,500};
    for (unsigned t=0;t<sizeof(sizes)/sizeof(sizes[0]);t++){
        int n=sizes[t];
        double *bx=malloc(n*6*sizeof(double));
        int32_t *o1=malloc(n*n*2*sizeof(int32_t));
        int32_t *o2=malloc(n*n*2*sizeof(int32_t));
        int64_t *lo=malloc(n*3*sizeof(int64_t)), *hi=malloc(n*3*sizeof(int64_t));
        for (int trial=0;trial<40;trial++){
            for (int i=0;i<n;i++){
                double x=(rand()%2000)/100.0-10, y=(rand()%500)/100.0, z=(rand()%2000)/100.0-10;
                double w=0.6+((rand()%100)/100.0)*1.4, h=1.8, d=0.6;
                bx[i*6]=x; bx[i*6+1]=y; bx[i*6+2]=z;
                bx[i*6+3]=x+w; bx[i*6+4]=y+h; bx[i*6+5]=z+d; }
            CellSize c={1.8,1.8,1.8};
            int a=hashed_old(bx,n,&c,o1,n*n*2);
            int b=hashed_new(bx,n,&c,o2,n*n*2,lo,hi);
            cases++;
            if (a!=b || (a>0 && memcmp(o1,o2,(size_t)a*2*sizeof(int32_t))!=0)) {
                printf("MISMATCH n=%d trial=%d old=%d new=%d\n",n,trial,a,b);
                fails++; }
        }
        free(bx);free(o1);free(o2);free(lo);free(hi);
    }
    printf("%d cases, %d mismatches\n", cases, fails);
    return fails?1:0;
}
