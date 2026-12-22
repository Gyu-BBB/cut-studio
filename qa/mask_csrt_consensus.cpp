// Optional QA-only OpenCV candidate. The process sees anonymous grayscale
// frames and a seed geometry on stdin/argv, not file names, projects or data.
#include <opencv2/core.hpp>
#include <opencv2/imgproc.hpp>
#include <opencv2/tracking.hpp>

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

namespace {
constexpr int W=320,H=180,MAX=48;
constexpr double NCC=.68,MIN_STDDEV=10;
cv::Point2f center(cv::Rect r) {return {float(r.x+r.width/2.),float(r.y+r.height/2.)};}

bool inside(cv::Rect r) {
    return r.width>=10&&r.height>=10&&r.x>=0&&r.y>=0&&r.x+r.width<=W&&r.y+r.height<=H;
}

cv::Mat signature(const cv::Mat& source,cv::Rect r) {
    int x=r.width/8,y=r.height/8;
    r={r.x+x,r.y+y,r.width-2*x,r.height-2*y};
    cv::Mat sample;
    cv::resize(source(r),sample,cv::Size(24,24),0,0,cv::INTER_AREA);
    sample.convertTo(sample,CV_32F);
    cv::Scalar avg,deviation;
    cv::meanStdDev(sample,avg,deviation);
    if(deviation[0]<MIN_STDDEV)return {};
    sample-=avg[0];
    return sample/cv::norm(sample);
}

int refusal(int sample,const char* reason) {
    std::cout<<"{\"ok\":false,\"sample\":"<<sample<<",\"reason\":\""<<reason<<"\"}\n";
    return 0;
}

bool near(cv::Rect a,cv::Rect b,cv::Rect seed) {
    const auto inter=(a&b).area(), united=a.area()+b.area()-inter;
    return united>0&&double(inter)/united>=.70
           &&cv::norm(center(a)-center(b))<=std::max(2.5,.10*std::min(seed.width,seed.height));
}

bool plausible(cv::Rect r,cv::Rect prev,cv::Rect seed) {
    if(!inside(r))return false;
    const auto s=std::sqrt(double(r.area())/seed.area());
    const auto step=std::sqrt(double(r.area())/prev.area());
    return s>=.65&&s<=1.65&&step>=.85&&step<=1.18&&cv::norm(center(r)-center(prev))<=32;
}
}

int main(int argc,char** argv) {
    if(argc!=6)return 2;
    try {
        cv::setNumThreads(1);cv::setRNGSeed(5861);
        const int count=std::stoi(argv[1]);
        const double x=std::stod(argv[2]),y=std::stod(argv[3]),w=std::stod(argv[4]),h=std::stod(argv[5]);
        if(count<4||count>MAX||!(x>=0&&x<W&&y>=0&&y<H&&w>=12&&w<=W*.5&&h>=12&&h<=H*.5))
            return refusal(0,"seedBounds");
        cv::Rect seed{int(std::lround(x-w/2)),int(std::lround(y-h/2)),int(std::lround(w)),int(std::lround(h))};
        if(!inside(seed))return refusal(0,"seedBounds");
        std::vector<cv::Mat> frames;
        for(int i=0;i<count;i++) {
            frames.emplace_back(H,W,CV_8UC1);
            if(!std::cin.read(reinterpret_cast<char*>(frames.back().data),W*H))return 2;
        }
        if(std::cin.peek()!=std::char_traits<char>::eof())return 2;
        const auto ref=signature(frames[0],seed);
        if(ref.empty())return refusal(0,"weakSeed");
        auto forward=cv::TrackerCSRT::create();forward->init(frames[0],seed);
        std::vector<cv::Rect> boxes{seed};
        std::vector<double> appearance{1};
        for(int n=1;n<count;n++) {
            auto box=boxes.back();
            if(!forward->update(frames[n],box)||!plausible(box,boxes.back(),seed))
                return refusal(n,"forwardLost");
            const auto sample=signature(frames[n],box);
            if(sample.empty())return refusal(n,"weakAppearance");
            const double val=sample.dot(ref);
            if(!std::isfinite(val)||val<NCC)return refusal(n,"weakAppearance");
            boxes.push_back(box);appearance.push_back(val);
        }
        auto reverse=cv::TrackerCSRT::create();reverse->init(frames.back(),boxes.back());
        auto previous=boxes.back();
        for(int n=count-2;n>=0;n--) {
            auto box=previous;
            if(!reverse->update(frames[n],box)||!plausible(box,previous,seed)||!near(box,boxes[n],seed))
                return refusal(n,"reverseMismatch");
            previous=box;
        }
        std::cout<<std::setprecision(9)<<"{\"ok\":true,\"minAppearance\":"<<
            *std::min_element(appearance.begin(),appearance.end())<<",\"poses\":[";
        for(size_t i=0;i<boxes.size();i++) {
            if(i)std::cout<<",";
            const auto& b=boxes[i];const auto p=center(b);
            std::cout<<"["<<p.x<<","<<p.y<<",0,"<<std::sqrt(double(b.area())/seed.area())<<"]";
        }
        std::cout<<"]}\n";
    } catch(const std::exception&) {return 2;}
    return 0;
}
