#pragma once
class Servo {
 bool on=false;
 public:
 int angle=90;
 void write(int a){angle=a;}
 int attach(int){on=true;return 1;}
 void detach(){on=false;}
 bool attached(){return on;}
};
