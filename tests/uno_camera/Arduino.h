#pragma once
#include <cstdint>
#include <string>
#include <algorithm>
#include <sstream>
#include <iomanip>
using byte = uint8_t;
constexpr int LOW=0,HIGH=1,OUTPUT=1,INPUT_PULLUP=2,A2=16,A3=17,A4=18;
inline unsigned long clockUs=0;
inline int pins[32]={};
inline unsigned long millis(){return clockUs/1000;}
inline unsigned long micros(){return clockUs;}
inline void pinMode(int,int){}
inline void digitalWrite(int p,int v){pins[p]=v;}
inline int digitalRead(int p){return pins[p];}
template<class T> T constrain(T v,T a,T b){return std::max(a,std::min(v,b));}
#define F(x) x
struct SerialMock {
 std::string out;
 void begin(int){}
 void print(unsigned long n){out+=std::to_string(n);}
 void print(long n){out+=std::to_string(n);}
 void print(double n,int decimals){std::ostringstream s;s<<std::fixed<<std::setprecision(decimals)<<n;out+=s.str();}
 void print(char c){out+=c;}
 void print(const char* s){out+=s;}
 void println(const char* s){out+=s;out+='\n';}
 int available(){return 0;}
 char read(){return 0;}
};
inline SerialMock Serial;
