// Original test harness. Compiles the ACTUAL PCSX2x6 UART source files.
// Only core-wide host services are stubbed; real UART MMIO and game handlers run.
// This is not a complete emulator build.
#include "Config.h"
#include "DEV9/ACUART.h"
#include "DEV9/ACCORE.h"
#include "common/Console.h"
#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>
#include <thread>
#include <vector>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

// Isolated fixture constructors, not the real runtime initialization.
Pcsx2Config::CpuOptions::CpuOptions() {}
Pcsx2Config::GSOptions::GSOptions() {}
Pcsx2Config::SpeedhackOptions::SpeedhackOptions() {}
Pcsx2Config::GamefixOptions::GamefixOptions() {}
Pcsx2Config::ProfilerOptions::ProfilerOptions() {}
Pcsx2Config::EmulationSpeedOptions::EmulationSpeedOptions() {}
Pcsx2Config::SavestateOptions::SavestateOptions() {}
Pcsx2Config::SPU2Options::SPU2Options() {}
Pcsx2Config::DEV9Options::DEV9Options() {}
Pcsx2Config::USBOptions::USBOptions() {}
Pcsx2Config::PadOptions::PadOptions() {}
Pcsx2Config::FilenameOptions::FilenameOptions() {}
Pcsx2Config::AchievementsOptions::AchievementsOptions() {}
TraceLogFilters::TraceLogFilters() {}
Pcsx2Config::RecompilerOptions::RecompilerOptions() {}
TraceLogsEE::TraceLogsEE() {}
TraceLogsIOP::TraceLogsIOP() {}
TraceLogsMISC::TraceLogsMISC() {}
const char* Pcsx2Config::GSOptions::DEFAULT_CAPTURE_CONTAINER = "mp4";
Pcsx2Config::Pcsx2Config() {}
Pcsx2Config EmuConfig;

namespace Log { void Writev(LOGLEVEL, ConsoleColors, const char*, va_list) {} }
namespace ACCORE {
    std::atomic<int> interrupts{0};
    void intr(int n) { if (n == INTRN_UART) ++interrupts; }
}

static bool wait_until(auto pred, int n=1000) {
    for(int i=0;i<n;i++) {
        if(pred()) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
    return false;
}

int main() {
    const std::string path="/tmp/pine-real-acuart-"+std::to_string(getpid())+".sock";
    ::unsetenv("PINE_LOCO_COBRA_ENDPOINT");
    assert(!ACUART::SetupGameHandler("NM00021"));

    // Existing arcade protocols must continue working as before.
    assert(ACUART::SetupGameHandler("NM00001"));
    ACUART::IER=1;
    ACUART::s_device->Tick(240);
    assert(ACUART::Read16(ACUART_BASE + 0xA) & 1);
    for (unsigned char value : std::vector<unsigned char>{'C','0','1'})
        assert(ACUART::Read16(ACUART_BASE) == value);
    assert(!(ACUART::Read16(ACUART_BASE + 0xA) & 1));
    assert(!ACUART::SetupGameHandler("NM00021"));
    assert(!ACUART::s_device);  // No stale prior-game handler.

    assert(ACUART::SetupGameHandler("NM00010"));
    ACUART::Write16(ACUART_BASE,0x20);
    ACUART::Write16(ACUART_BASE,0x00);
    assert(ACUART::Read16(ACUART_BASE + 0xA) & 1);
    assert(ACUART::Read16(ACUART_BASE)==1);
    assert(ACUART::Read16(ACUART_BASE)==0);
    assert(!(ACUART::Read16(ACUART_BASE + 0xA)&1));

    int listener=::socket(AF_UNIX,SOCK_STREAM,0);
    assert(listener>=0);
    sockaddr_un addr{};
    addr.sun_family=AF_UNIX;
    std::memcpy(addr.sun_path,path.c_str(),path.size()+1);
    assert(::bind(listener,reinterpret_cast<sockaddr*>(&addr),sizeof addr)==0);
    assert(::listen(listener,1)==0);

    ::setenv("PINE_LOCO_COBRA_ENDPOINT",path.c_str(),1);
    assert(ACUART::SetupGameHandler("NM00021"));
    constexpr unsigned char init[]={2,7,0x10,0,0,0,0x31,3,0x25};
    // Exercise the initial-transmit race before the socket is accepted.
    for (unsigned char b:init) ACUART::Write16(ACUART_BASE,b);

    int client=::accept(listener,nullptr,nullptr);
    assert(client>=0);
    unsigned char got[sizeof init]{};
    size_t count=0;
    while(count<sizeof init) {
        auto n=::recv(client,got+count,sizeof init-count,0);
        assert(n>0);
        count+=static_cast<size_t>(n);
    }
    assert(std::memcmp(got,init,sizeof init)==0);

    unsigned char reply=6;
    assert(::send(client,&reply,1,0)==1);
    assert(wait_until([&]{return (ACUART::Read16(ACUART_BASE+0xA)&1)!=0;}));
    ACUART::IER=1;
    ACUART::s_device->Tick(1);
    assert(ACCORE::interrupts.load()>0);
    assert(ACUART::Read16(ACUART_BASE)==6);
    assert(!(ACUART::Read16(ACUART_BASE+0xA)&1));

    ACUART::s_device->Reset();
    ACUART::s_device.reset();
    ::close(client);
    ::close(listener);
    ::unlink(path.c_str());
    std::cout << "PASS real PCSX2x6 ACUART: RRV, BG3, Cobra opt-in, cold TX, RX, IRQ, reset\n";
    return 0;
}
