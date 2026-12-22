// QA-only sparse flow experiment. Reads bounded, raw grayscale frames on
// stdin. No model download, file opening, reseeding or recovery after gaps.
#include <opencv2/core.hpp>
#include <opencv2/imgproc.hpp>
#include <opencv2/video/tracking.hpp>
#include <opencv2/calib3d.hpp>

#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

namespace {
using cv::Point2f;
constexpr int W=320,H=180,MAX=48;
struct Pose { double x,y,a,s; };

bool distributed(const std::vector<Point2f>& points,const Point2f& center,double width,double height) {
    std::array<bool,4> seen{};
    float loX=W,hiX=0,loY=H,hiY=0;
    for (const auto& p:points) {
        seen[(p.x>=center.x?1:0)+(p.y>=center.y?2:0)]=true;
        loX=std::min(loX,p.x);hiX=std::max(hiX,p.x);
        loY=std::min(loY,p.y);hiY=std::max(hiY,p.y);
    }
    return std::count(seen.begin(),seen.end(),true)>=3 &&
           hiX-loX>=width*.38 && hiY-loY>=height*.38;
}

Pose transform(const cv::Mat& m,Point2f center) {
    const auto a=m.at<double>(0,0), b=m.at<double>(1,0);
    return {a*center.x-b*center.y+m.at<double>(0,2),
            b*center.x+a*center.y+m.at<double>(1,2),
            std::atan2(b,a)*180/CV_PI,std::hypot(a,b)};
}

bool inside(Point2f p) {
    return std::isfinite(p.x)&&std::isfinite(p.y)&&p.x>=4&&p.x<W-4&&p.y>=4&&p.y<H-4;
}

int refusal(int sample,const char* reason) {
    std::cout<<"{\"ok\":false,\"sample\":"<<sample<<",\"reason\":\""<<reason<<"\"}\n";
    return 0;
}
}

int main(int argc,char** argv) {
    if (argc!=6)return 2;
    try {
        cv::setNumThreads(1);
        cv::setRNGSeed(931);
        const int count=std::stoi(argv[1]);
        const Point2f center(std::stof(argv[2]),std::stof(argv[3]));
        const double w=std::stod(argv[4]),h=std::stod(argv[5]);
        if (count<4||count>MAX||!(w>=12&&w<=W*.5&&h>=12&&h<=H*.5)
            ||!inside({float(center.x-w/2),float(center.y-h/2)})||!inside({float(center.x+w/2),float(center.y+h/2)}))
            return refusal(0,"seedBounds");
        std::vector<cv::Mat> frames;
        for(int i=0;i<count;i++) {
            frames.emplace_back(H,W,CV_8UC1);
            if(!std::cin.read(reinterpret_cast<char*>(frames.back().data),W*H))return 2;
        }
        if(std::cin.peek()!=std::char_traits<char>::eof())return 2;
        cv::Mat mask(H,W,CV_8UC1,cv::Scalar(0));
        // Keep keypoints away from the mask border, where the flow window
        // otherwise picks up the background. Never add unseeded points later.
        cv::ellipse(mask,center,{int(w*.4),int(h*.4)},0,0,360,cv::Scalar(255),-1);
        std::vector<Point2f> begin;
        cv::goodFeaturesToTrack(frames[0],begin,50,.025,4,mask,5);
        if(begin.size()<6||!distributed(begin,center,w,h))return refusal(0,"weakSeed");
        const size_t seedCount=begin.size();
        const size_t quorum=std::max(size_t(6),(seedCount*3+4)/5);
        std::vector<Point2f> prev=begin;
        std::vector<Pose> path{{center.x,center.y,0,1}};
        for(int n=1;n<count;n++) {
            const cv::Size window(13,13);
            const cv::TermCriteria stop(cv::TermCriteria::COUNT|cv::TermCriteria::EPS,24,.02);
            std::vector<Point2f> next,back;
            std::vector<uchar> forward,reverse;
            std::vector<float> ferr,berr;
            cv::calcOpticalFlowPyrLK(frames[n-1],frames[n],prev,next,forward,ferr,window,2,stop);
            cv::calcOpticalFlowPyrLK(frames[n],frames[n-1],next,back,reverse,berr,window,2,stop);
            std::vector<Point2f> from,to;
            for(size_t i=0;i<prev.size();i++) {
                if(forward[i]&&reverse[i]&&inside(next[i])&&ferr[i]<=12&&berr[i]<=12&&cv::norm(back[i]-prev[i])<=1.15) {
                    from.push_back(begin[i]);to.push_back(next[i]);
                }
            }
            if(from.size()<quorum)return refusal(n,"flowConsistency");
            cv::Mat inliers,m=cv::estimateAffinePartial2D(from,to,inliers,cv::RANSAC,1.7,500,.99,8);
            if(m.empty())return refusal(n,"geometry");
            begin.clear();prev.clear();
            for(size_t i=0;i<from.size();i++)if(inliers.at<uchar>(int(i),0)) {
                begin.push_back(from[i]);prev.push_back(to[i]);
            }
            if(begin.size()<quorum||!distributed(begin,center,w,h))return refusal(n,"geometry");
            const auto pose=transform(m,center),prior=path.back();
            if(!inside({float(pose.x),float(pose.y)})||!std::isfinite(pose.a)||!std::isfinite(pose.s)
               ||pose.s<.65||pose.s>1.65||std::abs(pose.a)>90||std::abs(pose.a-prior.a)>18
               ||pose.s/prior.s<.85||pose.s/prior.s>1.18
               ||std::hypot(pose.x-prior.x,pose.y-prior.y)>32)return refusal(n,"pose");
            path.push_back(pose);
        }
        std::cout<<std::setprecision(9)<<"{\"ok\":true,\"seedPoints\":"<<seedCount<<",\"finalPoints\":"<<begin.size()<<",\"poses\":[";
        for(size_t i=0;i<path.size();i++) {
            if(i)std::cout<<",";
            const auto& p=path[i];std::cout<<"["<<p.x<<","<<p.y<<","<<p.a<<","<<p.s<<"]";
        }
        std::cout<<"]}\n";
    } catch(const std::exception&) { return 2; }
    return 0;
}
