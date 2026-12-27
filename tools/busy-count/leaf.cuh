// Busy ant leaf filter. Each lane receives all the marks of one list.
// Each lane owns the paint and the repetition detector for its list.
// Bits in shared memory, one word per row of each of four 32 by 32 tiles.
// No set of board coordinates is discarded. The translated grid is used only
// while its visited span and the initial marks still fit, else the CPU replays.
#pragma once
#include <cstdint>
#include <cuda_runtime.h>
namespace busy_gpu {
using U=unsigned;
constexpr int MAX_N=8, D=1024, stride=D/32, M=stride*stride, BIAS=16384;
struct alignas(16) Paint { U rows[32]; };
struct Start { U p[MAX_N]; };
struct Board {
    Paint *store;
    U *seen, *s;
    U lane,total,epoch;
    __device__ __forceinline__ int tag(U x,U y) const {
        return ((y>>5 & (stride-1))*stride+(x>>5 & (stride-1)))*total+lane;
    }
    __device__ __forceinline__ int row(U x,U y) const {
        return (((y&63)*2)|((x>>5)&1))*32;
    }
    __device__ __forceinline__ void paint(U p) {
        U x=p&65535,y=p>>16,i=tag(x,y);
        if(seen[i]!=epoch) {
            Paint tile;
            #pragma unroll
            for(int j=0;j<32;++j) tile.rows[j]=0;
            store[i]=tile;
            seen[i]=epoch;
        }
        store[i].rows[y&31]|=1u<<(x&31);
    }
    __device__ __forceinline__ void copy(U x,U y,bool out) {
        int i=tag(x,y), first=row(x,y);
        if(out) {
            Paint tile;
            #pragma unroll
            for(int j=0;j<32;j++) tile.rows[j]=s[first+j*64];
            store[i]=tile;
            seen[i]=epoch;
        } else {
            // Absent tiles appear white. The storage starts zeroed for all lanes.
            U mask=0u-U(seen[i]==epoch);
            const Paint tile=store[i];
            #pragma unroll
            for(int j=0;j<32;j++) s[first+j*64]=tile.rows[j]&mask;
        }
    }
    __device__ __forceinline__ static bool edge(U p,U anchor) {
        return ((p-anchor-0x00080008u)|(anchor+0x00370037u-p))&0x80008000u;
    }
    __device__ __noinline__ U slide(U p,U anchor) {
        do {
            U x=anchor&65535,y=anchor>>16;
            int a=int(p&65535)-int(x),b=int(p>>16)-int(y);
            if(a<8 || a>=56) {
                U old=a<8?x+32:x, next=a<8?x-32:x+64;
                copy(old,y,true); copy(old,y+32,true);
                copy(next,y,false); copy(next,y+32,false);
                x+=a<8?-32:32;
            } else {
                U old=b<8?y+32:y, next=b<8?y-32:y+64;
                copy(x,old,true); copy(x+32,old,true);
                copy(x,next,false); copy(x+32,next,false);
                y+=b<8?-32:32;
            }
            anchor=x|(y<<16);
        } while(edge(p,anchor));
        return anchor;
    }
};

struct Box {
    int a0=0,a1=0,b0=0,b1=0;
    __device__ __forceinline__ void add(U p) {
        int x=int(p&65535)-BIAS,y=int(p>>16)-BIAS;
        int a=x+y,b=x-y;
        a0=min(a0,a); a1=max(a1,a);
        b0=min(b0,b); b1=max(b1,b);
    }
    __device__ __forceinline__ int top(bool a,bool positive) const {
        return a?(positive?a1:-a0):(positive?b1:-b0);
    }
    __device__ __forceinline__ void include(Box b) {
        a0=min(a0,b.a0); a1=max(a1,b.a1);
        b0=min(b0,b.b0); b1=max(b1,b.b1);
    }
};
struct Scan {
    U p,origin,colour0,colour1,colour2,colour3;
    int d,e,same,before;
    Box all,old;
    __device__ __forceinline__ void prepare(Board b,const Start &start,int n) {
        p=(BIAS<<16)|BIAS;
        d=65536; e=1;
        same=0; before=0;
        colour0=colour1=colour2=colour3=0;
        all={}; old={};
        for(int i=0;i<n;++i) {
            U q=start.p[i];
            b.paint(q); all.add(q);
        }
        origin=p-0x00200020u;
        #pragma unroll
        for(int j=0;j<4;j++) b.copy(BIAS-32+(j%2)*32,BIAS-32+(j/2)*32,false);
    }
    // Return 0 for continue, -1 for CPU fallback, 1 for an upper bound.
    __device__ __forceinline__ int lap(Board b) {
        U x=p,w=0,v0=0,v1=0,v2=0,v3=0;
        int prev=d;
        Box here;
        int a=int(x&65535)-BIAS,c=int(x>>16)-BIAS;
        here.a0=here.a1=a+c; here.b0=here.b1=a-c;
        #pragma unroll 1
        for(int i=0;i<13;i++) {
            if(Board::edge(p,origin)) origin=b.slide(p,origin);
            #pragma unroll
            for(int j=0;j<8;j++) {
                U z=b.row(p,p>>16),col=b.s[z],k=p&31,turn=(col>>k)&1;
                b.s[z]=col^(1u<<k);
                w=(w<<1)|turn;
                int next=turn?-e:e;
                e=turn?d:-d; d=next; p+=U(next);
            }
            if(i==3) v0=w; if(i==7) v1=w; if(i==11) v2=w;
            here.add(p);
        }
        v3=w&255u;
        bool repeat=(before==prev && prev==d && v0==colour0 &&
                     v1==colour1 && v2==colour2 && v3==colour3);
        before=prev; colour0=v0; colour1=v1; colour2=v2; colour3=v3;
        if(!repeat) {same=0;old=all;}
        else same++;
        all.include(here);
        // Points sampled every 8 moves. Both diagonal coordinates of any
        // omitted read differ by <=4 from those of one of the samples.
        if(all.a1-all.a0+all.b1-all.b0>2*(D-128)) return -1;
        int sx=int(p&65535)-int(x&65535),sy=int(p>>16)-int(x>>16);
        if(same>=4 && abs(sx)==2 && abs(sy)==2) {
            bool u=sx==sy,plus=sx>0;
            int lo=-here.top(u,!plus)-4,hi=here.top(u,plus)+4;
            if(lo>old.top(u,plus)+4 && hi-lo<4*(same+1)) return 1;
        }
        return 0;
    }
};

// Epochs are local to a lane and unique until this kernel returns.
// Interleave 32 simulations so that identical row numbers use different banks.
__global__ void finish(const Start *lists,U *upper,U limit,int n,Paint *store,U *tags,U *next) {
    extern __shared__ U quick[];
    int lane=blockDim.x*blockIdx.x+threadIdx.x;
    Board b{store,tags,quick+(threadIdx.x>>5)*4096+(threadIdx.x&31),
            U(lane),blockDim.x*gridDim.x,0};
    Scan f;
    U index=0,steps=0;
    bool need=true,done=false;
    for(;;) {
        U votes=__ballot_sync(0xffffffffu,need && !done);
        if(votes) {
            int boss=__ffs(votes)-1;
            U base=0;
            if((threadIdx.x&31)==boss) base=atomicAdd(next,U(__popc(votes)));
            base=__shfl_sync(0xffffffffu,base,boss);
            if(need && !done) {
                index=base+__popc(votes&((1u<<(threadIdx.x&31))-1u));
                if(index>=limit) done=true;
                else {
                    ++b.epoch;
                    f.prepare(b,lists[index],n);
                    need=false;
                    steps=0;
                }
            }
        }
        if(__all_sync(0xffffffffu,done)) break;
        #pragma unroll 1
        for(int j=0;j<8;j++) if(!need) {
            int verdict=f.lap(b); steps+=104;
            if(verdict || steps>=1200000) {
                U result=steps-104u*(f.same+1);
                upper[index]=verdict==1 && result ? result : 0xffffffffu;
                need=true;
            }
        }
    }
}
}
