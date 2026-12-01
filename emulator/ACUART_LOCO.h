// SPDX-License-Identifier: MIT
// Experimental independent device shim for PCSX2x6 ACUARTDevice.
// No game patching; no PINE port listener; no synchronous I/O in CPU callbacks.
#pragma once

#include "ACUART_GLUE.h"
#include "ACUART.h"
#include "ACCORE.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <deque>
#include <mutex>
#include <string>
#include <thread>

#ifdef _WIN32
#include <windows.h>
#else
#include <cerrno>
#include <fcntl.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#endif

namespace PiNELoCo {

// This shim only transports bytes; YACardEmu implements the Sanwa device.
// Host setting PINE_LOCO_COBRA_ENDPOINT must explicitly select one LOCAL endpoint
// per cabinet. No device is installed unless the game is Cobra and opted in.
class ExternalUART final : public ACUARTDevice {
public:
    explicit ExternalUART(std::string endpoint) : endpoint_(std::move(endpoint)) {
        worker_ = std::thread([this] { Run(); });
    }
    ~ExternalUART() override {
        stop_.store(true);
        if (worker_.joinable()) worker_.join();
    }
    ExternalUART(const ExternalUART&) = delete;
    ExternalUART& operator=(const ExternalUART&) = delete;

    void Reset() override {
        std::lock_guard<std::mutex> lock(mutex_);
        rx_.clear();
        tx_.clear();
        connected_.store(false);
        first_session_ = true;
        initial_deadline_ = std::chrono::steady_clock::now() + std::chrono::milliseconds(500);
        ++generation_; // worker reopens the transport to discard stale bytes
    }
    void TxByte(u8 value) override {
        std::lock_guard<std::mutex> lock(mutex_);
        // Preserve early boot traffic for a bounded startup window only.
        if (!connected_.load() && (!first_session_ ||
                std::chrono::steady_clock::now() >= initial_deadline_)) return;
        if (tx_.size() >= kLimit) {
            ++generation_; // force reconnect rather than corrupting a packet
            rx_.clear();
            tx_.clear();
            connected_.store(false);
            return;
        }
        tx_.push_back(value);
    }
    bool RxByte(u8& value) override {
        std::lock_guard<std::mutex> lock(mutex_);
        if (rx_.empty()) return false;
        value = rx_.front();
        rx_.pop_front();
        return true;
    }
    bool HasData() const override {
        std::lock_guard<std::mutex> lock(mutex_);
        return !rx_.empty();
    }
    void Tick(u32) override {
        if ((ACUART::IER & 1) && HasData()) ACCORE::intr(ACCORE::INTRN_UART);
    }
    bool IsConnected() const { return connected_.load(); }

private:
    static constexpr size_t kLimit = 65536;
    std::string endpoint_;
    std::atomic<bool> stop_{false};
    std::atomic<bool> connected_{false};
    std::thread worker_;
    mutable std::mutex mutex_;
    std::deque<u8> tx_, rx_;
    unsigned generation_ = 0;
    bool first_session_ = true;
    std::chrono::steady_clock::time_point initial_deadline_ =
        std::chrono::steady_clock::now() + std::chrono::milliseconds(500);

#ifdef _WIN32
    using Socket = HANDLE;
    static constexpr Socket kInvalid = INVALID_HANDLE_VALUE;
    Socket Open() {
        // Windows pipe server is YACardEmu, not the emulator.
        if (endpoint_.rfind(R"(\\.\pipe\)", 0) != 0) return kInvalid;
        return CreateFileA(endpoint_.c_str(), GENERIC_READ | GENERIC_WRITE, 0,
                           nullptr, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, nullptr);
    }
    static void Close(Socket pipe) { if (pipe != kInvalid) CloseHandle(pipe); }
    static bool Readiness(Socket pipe, size_t& count) {
        DWORD pending = 0;
        if (!PeekNamedPipe(pipe, nullptr, 0, nullptr, &pending, nullptr)) return false;
        count = pending;
        return true;
    }
    static int Transfer(Socket pipe, u8* data, unsigned len, bool write) {
        OVERLAPPED ov{};
        ov.hEvent = CreateEventA(nullptr, TRUE, FALSE, nullptr);
        if (!ov.hEvent) return -1;
        DWORD done = 0;
        BOOL ok = write ? WriteFile(pipe, data, len, &done, &ov)
                        : ReadFile(pipe, data, len, &done, &ov);
        if (!ok && GetLastError() == ERROR_IO_PENDING) {
            if (WaitForSingleObject(ov.hEvent, 30) != WAIT_OBJECT_0)
                CancelIoEx(pipe, &ov);
            // Reap the completed/cancelled operation before freeing its stack OVERLAPPED.
            ok = GetOverlappedResult(pipe, &ov, &done, TRUE);
        }
        CloseHandle(ov.hEvent);
        return ok ? static_cast<int>(done) : -1;
    }
    static int Send(Socket pipe, u8* data, unsigned len) { return Transfer(pipe, data, len, true); }
    static int Receive(Socket pipe, u8* data, unsigned len) { return Transfer(pipe, data, len, false); }
#else
    using Socket = int;
    static constexpr Socket kInvalid = -1;
    Socket Open() {
        if (endpoint_.empty() || endpoint_[0] != '/' || endpoint_.size() >= sizeof(sockaddr_un::sun_path))
            return kInvalid;
        Socket fd = ::socket(AF_UNIX, SOCK_STREAM, 0);
        if (fd < 0) return kInvalid;
        int flags = fcntl(fd, F_GETFL, 0);
        if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) {
            ::close(fd); return kInvalid;
        }
        sockaddr_un addr{};
        addr.sun_family = AF_UNIX;
        std::memcpy(addr.sun_path, endpoint_.c_str(), endpoint_.size() + 1);
        if (::connect(fd, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) < 0) {
            if (errno != EINPROGRESS) { ::close(fd); return kInvalid; }
            pollfd desc{fd, POLLOUT, 0};
            if (poll(&desc, 1, 25) != 1) { ::close(fd); return kInvalid; }
            int status = 0;
            socklen_t len = sizeof(status);
            if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &status, &len) < 0 || status) {
                ::close(fd); return kInvalid;
            }
        }
        return fd;
    }
    static void Close(Socket fd) { if (fd != kInvalid) ::close(fd); }
    static int Send(Socket fd, u8* data, unsigned len) {
        const auto n = ::send(fd, data, len, MSG_DONTWAIT | MSG_NOSIGNAL);
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) return 0;
        return static_cast<int>(n);
    }
    static int Receive(Socket fd, u8* data, unsigned len) {
        const auto n = ::recv(fd, data, len, MSG_DONTWAIT);
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) return 0;
        if (n == 0) return -1; // clean socket close
        return static_cast<int>(n);
    }
#endif

    void Drop() {
        std::lock_guard<std::mutex> lock(mutex_);
        connected_.store(false);
        tx_.clear();
        rx_.clear();
    }

    void Run() {
        Socket sock = kInvalid;
        unsigned socket_generation = 0;
        std::array<u8, 1024> data{};
        while (!stop_.load()) {
            if (sock == kInvalid) {
                {
                    std::lock_guard<std::mutex> lock(mutex_);
                    if (first_session_ && std::chrono::steady_clock::now() >= initial_deadline_)
                        tx_.clear(); // never replay stale boot commands to a late reader
                }
                sock = Open();
                if (sock == kInvalid) {
                    std::this_thread::sleep_for(std::chrono::milliseconds(80));
                    continue;
                }
                {
                    std::lock_guard<std::mutex> lock(mutex_);
                    if (!first_session_) tx_.clear();
                    rx_.clear();
                    first_session_ = false;
                    socket_generation = generation_;
                    connected_.store(true);
                }
            }
            std::array<u8, 1024> outgoing{};
            unsigned to_send = 0;
            {
                std::lock_guard<std::mutex> lock(mutex_);
                if (socket_generation != generation_) {
                    Close(sock); sock = kInvalid;
                    continue;
                }
                to_send = static_cast<unsigned>(std::min(tx_.size(), outgoing.size()));
                for (unsigned i = 0; i < to_send; ++i) outgoing[i] = tx_[i];
            }
            bool broken = false;
            if (to_send) {
                int sent = Send(sock, outgoing.data(), to_send);
                if (sent < 0) broken = true;
                else if (sent) {
                    std::lock_guard<std::mutex> lock(mutex_);
                    if (socket_generation == generation_)
                        for (int i=0; i<sent; ++i) tx_.pop_front();
                }
            }
            if (!broken) {
#ifdef _WIN32
                size_t available = 0;
                if (!Readiness(sock, available)) broken = true;
                else if (available > 0) {
                    int received = Receive(sock, data.data(), static_cast<unsigned>(std::min(available, data.size())));
#else
                int received = Receive(sock, data.data(), static_cast<unsigned>(data.size()));
#endif
#ifdef _WIN32
                    if (received <= 0) broken = true;
#else
                if (received < 0) broken = true;
                if (received > 0) {
#endif
                    if (!broken) {
                        std::lock_guard<std::mutex> lock(mutex_);
                        if (socket_generation == generation_) {
                            if (rx_.size() + static_cast<size_t>(received) > kLimit) broken = true;
                            else for (int i=0; i<received; ++i) rx_.push_back(data[i]);
                        }
                    }
                }
            }
            if (broken) {
                Close(sock); sock = kInvalid;
                Drop();
            } else {
                std::this_thread::sleep_for(std::chrono::milliseconds(2));
            }
        }
        Close(sock);
        Drop();
    }
};
} // namespace PiNELoCo
