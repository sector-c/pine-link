#include "ACUART_LOCO.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <vector>
#include <chrono>
#include <thread>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

namespace ACUART { u16 IER=1; }
namespace ACCORE {std::atomic<int> calls{0};}
int main(){
  const std::string path="/tmp/pine-loco-cpp-smoke-"+std::to_string(getpid())+".sock";
  int fd=::socket(AF_UNIX,SOCK_STREAM,0);assert(fd>=0);
  sockaddr_un a{};a.sun_family=AF_UNIX;
  std::memcpy(a.sun_path,path.c_str(),path.size()+1);
  assert(bind(fd,reinterpret_cast<sockaddr*>(&a),sizeof(a))==0);
  assert(listen(fd,1)==0);
  { PiNELoCo::ExternalUART dev(path);
    int c=accept(fd,nullptr,nullptr);assert(c>=0);
    for(int n=0;n<200 && !dev.IsConnected();++n)std::this_thread::sleep_for(std::chrono::milliseconds(2));
    assert(dev.IsConnected());
    for(u8 b: std::vector<u8>{0x02,0x07,0x10,0,0,0,0x31,0x03,0x25})dev.TxByte(b);
    u8 inbound[9]{};size_t taken=0;
    while(taken<9){ ssize_t n=recv(c,inbound+taken,9-taken,0);assert(n>0);taken+=n;}
    assert(inbound[0]==2 && inbound[2]==0x10 && inbound[8]==0x25);
    const u8 ack=0x06;assert(send(c,&ack,1,0)==1);
    for(int n=0;n<500 && !dev.HasData();++n)std::this_thread::sleep_for(std::chrono::milliseconds(2));
    assert(dev.HasData());dev.Tick(1);assert(ACCORE::calls.load()>0);
    u8 value=0;assert(dev.RxByte(value)&&value==6);assert(!dev.HasData());
    dev.Reset();assert(!dev.HasData());
    ::close(c);
  }
  ::close(fd);::unlink(path.c_str());
  std::cout<<"PASS external UART localhost C++ roundtrip and interrupt"<<std::endl;
}
