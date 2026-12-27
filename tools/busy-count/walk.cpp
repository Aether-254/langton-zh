// Busy ant. Independent branching reference and witness replay.
// walk max_n max_radius   (computes every smaller pair too)
// walk check x y x y ...  (all given marks present from the start)
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <tuple>
#include <vector>
#include <stdexcept>
using namespace std;

constexpr int S = 2048, O = S/2, L = 104, K = 5, cap = 3000000;
constexpr int delta[] = {S,1,-S,-1};
int pos(int x,int y) { return (y+O)*S+x+O; }
int X(int p) {return (p & (S-1))-O;}
int Y(int p) {return (p >> 11)-O;}
int radius(int p) {return max(abs(X(p)),abs(Y(p)));}
int proj(int p,int dx,int dy) {return X(p)*dx+Y(p)*dy;}
struct Extrema {
    int bound[4]={0,0,0,0};
    inline void add(int p) {
        int a=X(p)+Y(p), b=X(p)-Y(p);
        bound[0]=max(bound[0],a); bound[1]=max(bound[1],b);
        bound[2]=max(bound[2],-b); bound[3]=max(bound[3],-a);
    }
    int get(int dx,int dy) const {return bound[(dx<0)*2+(dy<0)];}
};
struct Record {
    int T=-1, sx=0, sy=0;
    vector<int> black;
    void print() const {
        printf("\"steps\":%d,\"shift\":[%d,%d],\"black\":[",T,sx,sy);
        for(size_t j=0;j<black.size();++j)
            printf("%s[%d,%d]",j?",":"",X(black[j]),Y(black[j]));
        printf("]");
    }
};
struct Table {
    int n,R;
    struct Cell { Record best; uint64_t count=0; };
    vector<Cell> data;
    Table(int n,int R):n(n),R(R),data((n+1)*(R+1)){}
    Cell &at(int k,int r) {return data.at(k*(R+1)+r);}
    void add(const vector<int> &b,int t,int sx,int sy) {
        int r=0;
        for(int p:b) r=max(r,radius(p));
        auto &q=at(int(b.size()),r);
        ++q.count;
        if(t>q.best.T || (t==q.best.T && b<q.best.black)) q.best={t,sx,sy,b};
    }
    void dump() {
        for(int n0=0;n0<=n;n0++) {
            Record a;
            uint64_t tot=0;
            for(int r=0;r<=R;r++) {
                Record prev;
                if(n0) prev=at(n0-1,r).best;
                auto &c=at(n0,r);
                if(c.best.T>a.T) a=c.best;
                if(prev.T>a.T) a=prev;
                c.best=a;
                tot+=c.count;
                printf("{\"n\":%d,\"R\":%d,\"lists_exact_n\":%llu,",n0,r,(unsigned long long)tot);
                a.print(); puts("}");
            }
        }
    }
};

struct Walker {
    vector<unsigned char> board = vector<unsigned char>(S*S);
    vector<int> path = vector<int>(cap);
    vector<int> marks;
    Table &table;
    uint64_t work=0;
    int part=0, parts=1;
    int exact=-1;
    // Optional outer scheduler. The tree and the first-read test stay here.
    using Send = void (*)(void *,const vector<int>&,int);
    Send last=nullptr;
    void *mail=nullptr;
    Walker(Table &tab): table(tab) {}
    void stop(int t,int p) {
        fprintf(stderr,"OPEN t=%d p=%d,%d start",t,X(p),Y(p));
        for(auto q:marks) fprintf(stderr," %d,%d",X(q),Y(q));
        fputc('\n',stderr);
        throw runtime_error("unsettled start");
    }
    // path[t] is 4 * position + (2 if seen) + colour before the turn.
    // 5 translated laps, all old paint strictly behind the fifth lap,
    // lap j doesn't touch lap 0 for j >= 5. Turn repetition now inducts.
    bool proof(int t,int p,const Extrema& old,bool children,int R,Record &ans) {
        const int base=t-K*L;
        const int u=path[t-L]>>2;
        int sx=X(p)-X(u), sy=Y(p)-Y(u);
        if(abs(sx)!=2 || abs(sy)!=2) return false;
        int stride=4*(sx+sy*S);
        if((path[base]>>2)+K*(stride/4)!=p) return false;
        for(int i=t-1;i>=base+L;--i) {
            if(((path[i]^path[i-L])&1) || (path[i]>>2)-(path[i-L]>>2)!=stride/4) return false;
        }
        // The first step follows from the rotation between the first two poses.
        // Equal turns & equal next displacement imply identical headings.
        int dx=sx/2,dy=sy/2,lo=10*S,hi=-lo;
        for(int i=base;i<base+L;i++) {
            int v=proj(path[i]>>2,dx,dy);
            lo=min(lo,v); hi=max(hi,v);
        }
        if(hi-lo>=4*K || lo+4*(K-1)<=old.get(dx,dy)) return false;
        if(children && lo+4*K<=2*R) return false;
        int first=base;
        while(first>0 && !((path[first-1]^path[first-1+L])&1)) --first;
        ans={first,sx,sy,marks};
        return true;
    }
    void visit(int p,int d,int t,Extrema box,int left,bool mark=false) {
        const int entry=t;
        if(mark) {
            marks.push_back(p);
            board[p]=1;
        }
        Extrema history[K];
        Record rec;
        const int R=table.R;
        int serial=0;
        for(;;) {
            int j=t-entry;
            if(t>=cap || radius(p)>=O-1) stop(t,p);
            if(j%L==0) {
                int i=(j/L)%K;
                if(j>=K*L && proof(t,p,history[i],left!=0,R,rec)) break;
                history[i]=box;
            }
            unsigned c=board[p];
            if(left && !c && radius(p)<=R && (marks.size() || serial++%parts==part)) {
                if(left==1 && last) last(mail,marks,p);
                else visit(p,d,t,box,left-1,true);
            }
            path[t++]=4*p+c;
            board[p]=2|((c&1)^1);
            d=(d+1+2*(c&1))&3;
            box.add(p);
            p+=delta[d];
        }
        work+=t-entry;
        exact=rec.T;
        table.add(marks,rec.T,rec.sx,rec.sy);
        while(t>entry) {
            int v=path[--t]; board[v>>2]=v&3;
        }
        if(mark) { board[path[entry]>>2]=0; marks.pop_back(); }
    }
    void preset(const vector<int>& a, int left=0) {
        Extrema box;
        for(int p:a) {
            if(board.at(p)) throw invalid_argument("duplicate square");
            board.at(p)=1; box.add(p);
        }
        marks=a;
        if(!left || !a.size()) { visit(pos(0,0),0,0,box,left); return; }
        int p=pos(0,0),d=0,t=0,k=int(a.size());
        for(;k>0;) {
            if(t>=cap || radius(p)>=O-1) stop(t,p);
            int c=board[p];
            k-=c==1;
            path[t++]=4*p+c;
            board[p]=2|((c&1)^1);
            d=(d+1+2*(c&1))&3; box.add(p); p+=delta[d];
        }
        visit(p,d,t,box,left);
    }
};
#ifndef BUSY_LIBRARY
int main(int argc,char **argv) {
    if(argc<2 || (argc<3 && string(argv[1])!="check")) return 2;
    string mode=argv[1];
    if(mode=="check") {
        int k=2;
        if((argc-k)%2) return 2;
        vector<int> b;
        for(;k<argc;k+=2) {
            int x=stoi(argv[k]),y=stoi(argv[k+1]);
            if(abs(x)>=O-1 || abs(y)>=O-1) return 2;
            b.push_back(pos(x,y));
        }
        if (b.size()>8) return 2;
        int r=0;
        for(int p:b) r=max(r,radius(p));
        Table tab(int(b.size()),r);
        Walker w(tab); w.preset(b);
        printf("{"); tab.at(int(b.size()),r).best.print(); puts("}");
    } else {
        int n=stoi(mode),R=stoi(argv[2]);
        if(n<0 || n>5 || R<0 || R>20 || (argc!=3 && argc!=5)) return 2;
        Table tab(n,R);
        Walker w(tab);
        if(argc==5) {
            w.part=stoi(argv[3]); w.parts=stoi(argv[4]);
            if(w.part<0 || w.parts<1 || w.part>=w.parts) return 2;
        }
        w.visit(pos(0,0),0,0,{},n);
        tab.dump();
        fprintf(stderr,"complete. %llu new steps\n",(unsigned long long)w.work);
    }
}
#endif
