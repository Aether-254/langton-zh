// Independent direct checks. Compile with g++ -O3 -std=c++20 -fopenmp sample.cpp -o sample
// Usage: ./sample threads < cases.txt     (cases from certify.py --export)
// No tree, packed tiles, diagonal cutoff or data structures from the counter.
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <set>
#include <vector>
#include <random>
#include <stdexcept>
#include <cstdlib>
using namespace std;
using Points = vector<pair<int,int>>;

struct Result { int t,u,v; };
struct Direct {
    static constexpr int W=2048, O=W/2, L=104, limit=4000000;
    vector<unsigned char> colour=vector<unsigned char>(W*W);
    vector<unsigned char> parity=vector<unsigned char>(W*W);
    vector<int> site;
    unsigned char turns[L]={};
    static int idx(int x,int y) { return x+O+W*(y+O); }
    static int X(int z) { return z%W-O; }
    static int Y(int z) { return z/W-O; }
    Result run(const Points &marks) {
        site.clear();
        int x=0,y=0,dx=0,dy=1,match=0;
        int xl=0,xh=0,yl=0,yh=0;
        auto box=[&](int a,int b) {
            if(abs(a)>=O-3 || abs(b)>=O-3) throw runtime_error("outside array");
            xl=min(xl,a); xh=max(xh,a); yl=min(yl,b); yh=max(yh,b);
        };
        for(auto [a,b]:marks) {
            box(a,b);
            if(colour[idx(a,b)]) throw runtime_error("duplicate");
            colour[idx(a,b)]=1;
        }
        for(int t=0;t<limit;) {
            int x0=x,y0=y,dx0=dx,dy0=dy;
            for(int j=0;j<L;++j) {
                box(x,y);
                int p=idx(x,y),c=colour[p];
                site.push_back(p);
                match=(t>=L && turns[j]==c)?match+1:0;
                turns[j]=c;
                colour[p]^=1;
                int a=dx;
                dx=c?-dy:dy; dy=c?a:-a;
                x+=dx; y+=dy; ++t;
            }
            int u=x-x0,v=y-y0;
            if(match<L || abs(u)!=2 || abs(v)!=2 || dx!=dx0 || dy!=dy0) continue;
            // Each future read lies on p+k*(u,v) for a read p of this lap.
            // Compare the entire two finite boards on these rays, compensating
            // for the translation. Undo this lap virtually via its flip parity.
            for(int j=t-L;j<t;++j) parity[site[j]]^=1;
            bool ok=true;
            for(int j=t-L;j<t && ok;++j) {
                int p=site[j],a=X(p),b=Y(p);
                for(;a>=xl && a<=xh && b>=yl && b<=yh;a+=u,b+=v) {
                    int z=idx(a,b);
                    if((colour[z]^parity[z])!=colour[z+u+W*v]) {ok=false; break;}
                }
            }
            for(int j=t-L;j<t;++j) parity[site[j]]^=1;
            if(!ok) continue;
            for(int p:site) colour[p]=0;
            for(auto [a,b]:marks) colour[idx(a,b)]=0;
            // Any 104-periodic suffix must start after the last disagreement.
            return {t-L-match,u,v};
        }
        throw runtime_error("unsettled start");
    }
};

int main(int argc,char **argv) {
    if(argc!=2 || atoi(argv[1])<=0) return 2;
    int threads=atoi(argv[1]);
    Direct verifier;
    int n,r,t,u,v,k,rows=0,record=-1;
    set<pair<int,int>> keys;
    while(cin>>n>>r>>t>>u>>v>>k) {
        if(n<0 || n>4 || r<0 || r>20 || k<0 || k>n || !keys.emplace(n,r).second) return 3;
        Points b(k);
        for(auto &[x,y]:b) if(!(cin>>x>>y) || max(abs(x),abs(y))>r) return 4;
        auto res=verifier.run(b);
        if(t!=res.t || u!=res.u || v!=res.v) return 5;
        if(n==4 && r==20) record=t;
        ++rows;
    }
    if(!cin.eof() || rows!=105 || record!=443580) return 6;
    cout<<"Table witnesses checked: "<<rows<<", 4 20 record "<<record<<endl;

    // Distinct uniform four-subsets. Reject biased residues and repeats.
    constexpr int draws=2000;
    mt19937_64 gen(20261226);
    auto pick=[&] {
        constexpr uint64_t side=41, size=side*side;
        uint64_t z; do {z=gen();} while(z<(-size)%size);
        return int(z%size);
    };
    set<array<int,4>> sample;
    while(sample.size()<draws) {
        array<int,4>a;
        for(int &q:a) q=pick();
        sort(a.begin(),a.end());
        if(adjacent_find(a.begin(),a.end())==a.end()) sample.insert(a);
    }
    int high=-1;
    Points winner;
    for(auto a:sample) {
        Points b;
        for(int q:a) b.emplace_back(q%41-20,q/41-20);
        int T=verifier.run(b).t;
        if(T>high) {high=T; winner=b;}
    }
    cout<<"Random boards: "<<sample.size()<<", maximum "<<high<<", marks";
    for(auto [x,y]:winner) cout<<" ("<<x<<","<<y<<")";
    cout<<endl;
    if(high>record) return 7;

    // All subsets of sizes 0..4, listed by increasing index. 81 pads a tuple.
    long long examined=0;
    int maximum=-1;
    #pragma omp parallel num_threads(threads) reduction(+:examined) reduction(max:maximum)
    {
        Direct walk;
        Points marks;
        #pragma omp for schedule(dynamic)
        for(int a=-1;a<=80;a++)
          for(int b=(a<0?81:a+1);b<=81;b++)
            for(int c=min(b+1,81);c<=81;c++)
              for(int d=min(c+1,81);d<=81;d++) {
                  marks.clear();
                  for(int q:{a,b,c,d}) if(q>=0 && q<81) marks.emplace_back(q%9-4,q/9-4);
                  maximum=max(maximum,walk.run(marks).t);
                  ++examined;
              }
    }
    cout<<"Exhaustive boards at R=4 with at most four marks: "<<examined<<", maximum "<<maximum<<endl;
    if(examined!=1752382 || maximum!=149266) return 8;
    cout<<"PASS"<<endl;
}
