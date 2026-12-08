"""Windows implementations of the desktop ports.

Each adapter drives a small snake_case protocol over the Win32 calls it needs, so its logic
runs anywhere against test doubles. ``lafz.adapters.windows.native`` implements those
protocols with ctypes on Windows only.
"""
