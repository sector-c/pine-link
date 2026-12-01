#include "ACUART_LOCO.h"
#include <cassert>
#include <chrono>
#include <cstring>
#include <iostream>
#include <string>
#include <thread>
namespace ACUART { u16 IER=1; }
namespace ACCORE { std::atomic<int> calls{0}; }
int main(int argc, char**argv) {
    assert(argc==2);
    PiNELoCo::ExternalUART dev(argv[1]);
    // A guest can transmit immediately after handler registration.
    constexpr u8 init[] = {0x02,0x07,0x10,0,0,0,0x31,0x03,0x25};
    for (u8 b:init)dev.TxByte(b);
    for (int i=0; i<700 && !dev.IsConnected();++i)
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    if (!dev.IsConnected())return 2;
    for (int i=0; i<1000 && !dev.HasData();++i)
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    u8 got=0;
    if (!dev.RxByte(got) || got!=0x06)return 3;
    std::cout<<"PASS native shim -> Unix socket -> PTY -> fake card ACK"<<std::endl;
    return 0;
}
