#ifdef _WIN32
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#endif
#include "C1231LR.h"
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <afunix.h>
using socket_handle = SOCKET;
static constexpr socket_handle INVALID_READER_SOCKET = INVALID_SOCKET;
static void close_reader_socket(socket_handle s){ closesocket(s); }
static int socket_read(socket_handle s, unsigned char* data, int size){ return recv(s, reinterpret_cast<char*>(data), size, 0); }
static int socket_send(socket_handle s, const unsigned char* data, int size){ return send(s, reinterpret_cast<const char*>(data), size, 0); }
#else
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
using socket_handle = int;
static constexpr socket_handle INVALID_READER_SOCKET = -1;
static void close_reader_socket(socket_handle s){ close(s); }
static int socket_read(socket_handle s, unsigned char* data, int size){ return int(read(s, data, size)); }
static int socket_send(socket_handle s, const unsigned char* data, int size){ return int(write(s, data, size)); }
#endif
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <cerrno>
#include <chrono>
#include <sstream>
#include <string>
#include <vector>
#include <memory>
#include <filesystem>
std::shared_ptr<spdlog::async_logger> g_logger = std::make_shared<spdlog::async_logger>();
static std::string hex(const std::vector<uint8_t> &v){
 static char s[]="0123456789abcdef";std::string out;
 for(auto b:v){if(!out.empty())out+=' ';out+=s[b>>4];out+=s[b&15];}return out;
}
static std::string since(const std::chrono::steady_clock::time_point &t){
 auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-t).count();return std::to_string(ms);
}
// Cobra EX/JP device lifecycle, not a response-byte rewrite.
// YACardEmu owns the card's actual positions, track bytes and persistence.
class CobraLifecycleReader : public C1231LR {
public:
 using C1231LR::C1231LR;
 CardIo::StatusCode ProcessCobra(std::vector<uint8_t>& input, std::vector<uint8_t>& output){
   const bool framed=input.size()>=8 && input[0]==2 && input[1]+2==input.size();
   const uint8_t cmd=framed?input[2]:0;
   const auto code=C1231LR::Process(input,output);
   if(code!=CardIo::Okay || output!=std::vector<uint8_t>{0x06}) return code;
   if(cmd==0xB0){
     if(status.r==R::NO_CARD && !m_cardSettings->reportDispenserEmpty){
       DispenseCard();
       if(status.r==R::DISPENSER_THERMAL) MoveCard(R::READ_WRITE_HEAD);
     }
     if(status.r==R::READ_WRITE_HEAD && status.p==P::NO_ERR){
       runningCommand=false;
       status.s=S::NO_JOB;
       printf("COBRA_DEVICE_DISPENSE_COMPLETED\n");fflush(stdout);
     }
   } else if(cmd==0x53 && status.r==R::READ_WRITE_HEAD){
     currentStep=1;
     Command_53_WriteData2();
     if(status.p==P::NO_ERR){
       currentStep=2;
       Command_53_WriteData2();
       printf("COBRA_DEVICE_CARD_WRITE_COMPLETED\n");fflush(stdout);
     }
   } else if(cmd==0x33 && status.r==R::READ_WRITE_HEAD){
     currentStep=1;
     Command_33_ReadData2();
     if(status.p==P::NO_ERR && !commandBuffer.empty()){
       printf("COBRA_DEVICE_CARD_READ_COMPLETED bytes=%zu\n",commandBuffer.size()-4);fflush(stdout);
     }
   }
   return code;
 }
};
int main(int argc,char **argv){
 if(argc<3 || (argc>3 && std::strcmp(argv[3],"--quiet")!=0)){fprintf(stderr,"usage: reader_socket socket cards-directory [--quiet]\n");return 1;}
 const bool quiet=argc>3;
#ifdef _WIN32
 WSADATA winsock{};if(WSAStartup(MAKEWORD(2,2),&winsock)!=0){fprintf(stderr,"Winsock startup failed\n");return 2;}
#endif
 std::filesystem::create_directories(argv[2]);
 std::string cards=argv[2];if(cards.back()!='/')cards+='/';
 CardIo::Settings settings;
 settings.mech="C1231LR";settings.cardName="card.bin";settings.cardPath=cards;
 settings.reportDispenserEmpty=false;
 CobraLifecycleReader reader(&settings);
 auto t=std::chrono::steady_clock::now();
 socket_handle fd=socket(AF_UNIX,SOCK_STREAM,0);if(fd==INVALID_READER_SOCKET){perror("socket");return 2;}
 sockaddr_un addr{};addr.sun_family=AF_UNIX;
 if(std::strlen(argv[1])>=sizeof(addr.sun_path)){fprintf(stderr,"socket name too long\n");return 2;}
 strcpy(addr.sun_path,argv[1]);std::remove(argv[1]);
 if(bind(fd,(sockaddr*)&addr,sizeof(addr)) || listen(fd,1)){perror("bind/listen");return 2;}
 printf("READY %s at %s\n",argv[1],since(t).c_str());fflush(stdout);
 socket_handle c=accept(fd,nullptr,nullptr);if(c==INVALID_READER_SOCKET){perror("accept");return 3;}
 printf("CONNECT %s\n",since(t).c_str());fflush(stdout);
 std::vector<uint8_t> rx;
 while(true){
  uint8_t b[4096];int n=socket_read(c,b,int(sizeof(b)));if(n<=0)break;
  rx.insert(rx.end(),b,b+n);
  while(!rx.empty()){
    size_t len=0;
    if(rx[0]==5)len=1;
    else if(rx[0]==2){if(rx.size()<2)break; len=size_t(rx[1])+2;if(len<8 || len>1024){fprintf(stderr,"invalid length %zu\n",len);return 4;} }
    else {fprintf(stderr,"INVALID BYTE %02x at %s\n",rx[0],since(t).c_str());rx.erase(rx.begin());continue;}
    if(rx.size()<len)break;
    auto command=std::vector<uint8_t>(rx.begin(),rx.begin()+len);
    rx.erase(rx.begin(),rx.begin()+len);
    if(!quiet){printf("TX %s %zu %s\n",since(t).c_str(),len,hex(command).c_str());fflush(stdout);}
    std::vector<uint8_t> reply;
    reader.ProcessCobra(command,reply);
    if(!command.empty())fprintf(stderr,"LEFTOVER %zu\n",command.size());
    if(!reply.empty()){
      if(!quiet){printf("RX %s %zu %s [state inserted=%d waiting=%d name=%s]\n",since(t).c_str(),reply.size(),hex(reply).c_str(),settings.insertedCard,settings.waitingForCard,settings.cardName.c_str());fflush(stdout);}
      size_t written=0;
      while(written<reply.size()){
        int n=socket_send(c,reply.data()+written,int(reply.size()-written));
        if(n<=0){perror("send");return 5;}
        written+=size_t(n);
      }
    }
  }
 }
 printf("DISCONNECT %s\n",since(t).c_str());fflush(stdout);
 close_reader_socket(c);close_reader_socket(fd);std::remove(argv[1]);
#ifdef _WIN32
 WSACleanup();
#endif
}
