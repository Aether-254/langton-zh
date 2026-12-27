// Busy ant. CPUs generate prefixes and recheck all possible records and exceptions.
// GPU certifies an upper bound for each leaf. No fixed highway word assumed.
// Usage: ./fast n R cpu_threads [sample_every [warps_per_SM [shard SHARDS]]]
#define BUSY_LIBRARY
#include "walk.cpp"
#include "leaf.cuh"
#include <thread>
#include <mutex>
#include <atomic>
#include <deque>
#include <condition_variable>
#include <chrono>
#include <memory>

using busy_gpu::U;
using busy_gpu::Start;
using busy_gpu::Paint;
using Clock=chrono::steady_clock;
constexpr int BATCH=1024*1024;
void cuda_check(cudaError_t v,const char *op) {
    if(v!=cudaSuccess) {fprintf(stderr,"%s: %s\n",op,cudaGetErrorString(v));exit(4);}
}
#define TRY(x) cuda_check((x),#x)
template<class T> void device(T *&target,size_t count) {
    TRY(cudaMalloc((void**)&target,count*sizeof(T)));
}
struct Accelerator {
    Start *lists;
    unsigned *tags,*index,*bounds;
    Paint *store;
    int blocks;
    Accelerator(int warps) {
        cudaDeviceProp dev{};
        TRY(cudaGetDeviceProperties(&dev,0));
        blocks=dev.multiProcessorCount*warps;
        fprintf(stderr,"%s, %d SMs, %d resident warps requested per SM\n",
                dev.name,dev.multiProcessorCount,warps);
        size_t count=32ull*blocks*busy_gpu::M;
        device(store,count); device(tags,count);
        device(lists,BATCH); device(bounds,BATCH); device(index,1);
        // No read of unspecified bits, even for an unseen tile.
        TRY(cudaMemset(store,0,count*sizeof(Paint)));
    }
    void run(const vector<Start> &a,int n,vector<unsigned> &out) {
        TRY(cudaMemset(tags,0,size_t(blocks)*32*busy_gpu::M*sizeof(U)));
        TRY(cudaMemset(index,0,4));
        TRY(cudaMemcpy(lists,a.data(),a.size()*sizeof(Start),cudaMemcpyHostToDevice));
        TRY(cudaMemset(bounds,0,a.size()*sizeof(U)));
        busy_gpu::finish<<<blocks,32,128*32*4>>>(lists,bounds,U(a.size()),n,store,tags,index);
        TRY(cudaGetLastError());
        TRY(cudaMemcpy(out.data(),bounds,a.size()*sizeof(U),cudaMemcpyDeviceToHost));
    }
};
using Batch=vector<Start>;
struct Pool {
    mutex mu;
    condition_variable give,take;
    deque<Batch> q;
    int running;
    Pool(int threads):running(threads){}
    void send(Batch &batch) {
        if(batch.empty()) return;
        unique_lock<mutex> l(mu);
        give.wait(l,[&]{return q.size()<24;});
        q.emplace_back();
        batch.swap(q.back());
        take.notify_one();
    }
    bool receive(Batch &batch) {
        unique_lock<mutex> l(mu);
        take.wait(l,[&]{return !q.empty() || !running;});
        if(q.empty()) return false;
        batch.swap(q.front());
        q.pop_front();
        give.notify_one();
        return true;
    }
};
struct Sender {
    Pool &pool;
    Batch batch;
    uint64_t sent=0;
    static void offer(void *user,const vector<int> &b,int extra) {
        Sender &s=*static_cast<Sender*>(user);
        Start a{};
        int j=0;
        for(int p:b) a.p[j++]=pack(p);
        a.p[j]=pack(extra);
        s.batch.push_back(a);
        s.sent++;
        if(s.batch.size()==BATCH) s.pool.send(s.batch);
    }
    static U pack(int p) {
        return U(X(p)+busy_gpu::BIAS)|(U(Y(p)+busy_gpu::BIAS)<<16);
    }
    static int unpack(U u) {
        return pos(int(u&65535)-busy_gpu::BIAS,int(u>>16)-busy_gpu::BIAS);
    }
};
struct Audit {
    Table &table;
    Walker slow;
    int n,R,sample;
    uint64_t tried=0,replayed=0,open=0,amount=0;
    vector<int> floor;
    Audit(Table &tab,int a):table(tab),slow(tab),n(tab.n),R(tab.R),sample(a),floor(R+1,-1){}
    void check(const Start &x,unsigned upper) {
        int r=0;
        for(int j=0;j<n;j++) r=max(r,radius(Sender::unpack(x.p[j])));
        bool audit=sample && tried%uint64_t(sample)==0;
        tried++;
        if(!upper || r>R) throw runtime_error("unwritten or out-of-range leaf");
        if(upper==0xffffffffu) ++open;
        else amount+=upper;
        if(!audit && upper<=unsigned(max(0,floor[r])) && floor[r]>=0) {
            table.at(n,r).count++;
            return;
        }
        vector<int> b;
        for(int j=0;j<n;j++) b.push_back(Sender::unpack(x.p[j]));
        ++replayed;
        slow.preset(b);
        int t=slow.exact;
        if(t<0 || unsigned(t)>upper) {
            fprintf(stderr,"GPU upper %u, CPU onset %d\n",upper,t);
            for(int p:b) fprintf(stderr," %d,%d",X(p),Y(p));
            throw runtime_error("bad upper bound");
        }
        for(int p:b) slow.board[p]=0;
        slow.marks.clear();
        // This is a true lower bound in every larger box, even if a tie
        // is not kept in its own exact-radius bucket.
        if(t>floor[r]) for(int j=r;j<=R && floor[j]<t;++j) floor[j]=t;
    }
};
static_assert(sizeof(unsigned)==4 && busy_gpu::MAX_N>=5);
static_assert(busy_gpu::BIAS>1024 && busy_gpu::BIAS+1024<65536);
int main(int argc,char **argv) {
    if(argc<4 || (argc>6 && argc!=8)) return 2;
    int n=stoi(argv[1]),R=stoi(argv[2]),workers=stoi(argv[3]);
    int sample=argc>=5?stoi(argv[4]):65536,warps=argc>=6?stoi(argv[5]):6;
    int shard=argc==8?stoi(argv[6]):0,shards=argc==8?stoi(argv[7]):1;
    if(sample<0) return 2;
    if(shards<=0 || shards>4096 || shard<0 || shard>=shards) return 2;
    if(n<1 || n>5 || R<0 || R>20 || workers<1 || workers>71 || warps<1 || warps>12) return 2;
    Accelerator gpu(warps);
    Table total(n,R);
    Pool stream(workers);
    vector<thread> threads;
    int parts=min(shards==1?2048:4096,(2*R+1)*(2*R+1));
    if(parts<shards || (n==1 && shards>1)) return 2;
    int roots=(parts-1-shard)/shards+1;
    fprintf(stderr,"ROOTS shard=%d shards=%d first=%d stride=%d parts=%d roots=%d\n",
        shard,shards,shard,shards,parts,roots);
    atomic<int> todo(shard);
    uint64_t made=0,hoststeps=0;
    auto start=Clock::now();
    for(int q=0;q<workers;++q) threads.emplace_back([&]{
        Table one(n,R);
        Sender out{stream};
        Walker w(one);
        w.parts=parts;
        w.mail=&out;
        w.last=Sender::offer;
        out.batch.reserve(BATCH);
        for(int i;(i=todo.fetch_add(shards))<parts;) {
            w.part=i;
            w.visit(pos(0,0),0,0,{},n);
        }
        stream.send(out.batch);
        lock_guard<mutex> l(stream.mu);
        made+=out.sent; hoststeps+=w.work;
        for(size_t j=0;j<one.data.size();j++) {
            auto &a=total.data[j], &b=one.data[j];
            if(b.count && j>=n*(R+1)) throw runtime_error("unexpected CPU leaf");
            a.count+=b.count;
            if(b.best.T>a.best.T || (b.best.T==a.best.T && b.best.black<a.best.black)) a.best=b.best;
        }
        --stream.running;
        stream.take.notify_one();
    });
    Table leaves(n,R);
    Audit verify(leaves,sample);
    Batch chunk;
    vector<U> upper(BATCH);
    double active=0, mark=0;
    auto now=[&]{return chrono::duration<double>(Clock::now()-start).count();};
    auto progress=[&]{
        double elapsed=now();
        fprintf(stderr,"n=%d R=%d %.3f s %.3f GPU s leaves=%llu CPU rechecks=%llu exceptions=%llu flight=%.5g G/s wall=%.5g G/s max=%d\n",
            n,R,elapsed,active,(unsigned long long)verify.tried,(unsigned long long)verify.replayed,
            (unsigned long long)verify.open,verify.amount*1e-9/max(active,1.e-6),
            verify.amount*1e-9/max(elapsed,1.e-6),verify.floor[R]);
        fflush(stderr);
        mark=elapsed;
    };
    while(stream.receive(chunk)) {
        double a=now();
        gpu.run(chunk,n,upper);
        active+=now()-a;
        for(size_t k=0;k<chunk.size();k++) verify.check(chunk[k],upper[k]);
        chunk.clear();
        if(now()-mark>30 || mark==0) progress();
    }
    for(auto &t:threads) t.join();
    progress();
    if(total.at(0,0).count!=uint64_t(roots) || made!=verify.tried) return 3;
    total.at(0,0).count=1;
    uint64_t found=0;
    for(int r=0;r<=R;r++) {
        auto &a=total.at(n,r);
        a=leaves.at(n,r); found+=a.count;
    }
    if(found!=made) return 5;
    total.dump();
    fprintf(stderr,"DONE n=%d R=%d leaves=%llu prefix steps=%llu\n",n,R,
        (unsigned long long)made,(unsigned long long)hoststeps);
}
