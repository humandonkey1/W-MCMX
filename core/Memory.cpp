/*
  MCM file compressor

  Copyright (C) 2013, Google Inc.
  Authors: Mathieu Chartier

  This file is part of the MCM/MCMX file compressor and is distributed
  under the GNU General Public License, version 3 or later.

  Portable allocation backend. The original file only implemented Windows
  VirtualAlloc and left other platforms at #error UNIMPLEMENTED.
*/

#include <cstdlib>
#include <cstring>
#include <new>

#include "Memory.hpp"
#include "Util.hpp"

MemMap::MemMap() : storage(nullptr), size(0)
{
}

MemMap::~MemMap()
{
  release();
}

void MemMap::resize(size_t bytes)
{
  if (bytes == size)
  {
    zero();
    return;
  }

  release();
  if (bytes == 0)
    return;

  // calloc gives the same zero-initialized semantics as the original
  // VirtualAlloc path and works in native builds, Emscripten and WASI.
  storage = std::calloc(1, bytes);
  if (storage == nullptr)
    throw std::bad_alloc();
  size = bytes;
}

void MemMap::release()
{
  if (storage != nullptr)
  {
    std::free(storage);
    storage = nullptr;
  }
  size = 0;
}

void MemMap::zero()
{
  if (storage != nullptr && size != 0)
    std::memset(storage, 0, size);
}
