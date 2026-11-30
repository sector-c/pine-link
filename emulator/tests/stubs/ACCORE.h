#pragma once
#include <atomic>
namespace ACCORE { constexpr int INTRN_UART=1; extern std::atomic<int> calls; inline void intr(int){++calls;} }
