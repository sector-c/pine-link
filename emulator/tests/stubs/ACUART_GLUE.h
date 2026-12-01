#pragma once
#include <cstdint>
using u8 = uint8_t;
using u32 = uint32_t;
using u16 = uint16_t;
class ACUARTDevice {
public:
 virtual ~ACUARTDevice() = default;
 virtual void Reset() {}
 virtual void Init() {}
 virtual void TxByte(u8) {}
 virtual bool RxByte(u8&) {return false;}
 virtual void Tick(u32) {}
 virtual bool HasData() const {return false;}
};
