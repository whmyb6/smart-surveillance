import mmap
import os
import struct
from pathlib import Path


class SharedMemoryManager:
    """管理共享内存的配置和操作"""

    # 共享内存配置
    SHARED_MEMORY_NAME = "global_system_exit_flag"  # 内存映射文件名
    SHARED_MEMORY_SIZE = 4  # 4字节，存储一个32位整数

    # 标志定义
    FLAG_FALSE = 0
    FLAG_TRUE = 1

    @classmethod
    def create_shared_memory(cls):
        """创建或打开共享内存映射文件"""
        # 在Windows上使用命名内存映射
        try:
            # 尝试创建新的内存映射
            shmem = mmap.mmap(-1, cls.SHARED_MEMORY_SIZE,
                              tagname=cls.SHARED_MEMORY_NAME,
                              access=mmap.ACCESS_WRITE)
            # 初始化标志为0
            shmem.write(struct.pack('I', cls.FLAG_FALSE))
        except FileNotFoundError:
            # 如果已存在，则打开
            shmem = mmap.mmap(-1, cls.SHARED_MEMORY_SIZE,
                              tagname=cls.SHARED_MEMORY_NAME,
                              access=mmap.ACCESS_WRITE)
        return shmem

    @classmethod
    def open_shared_memory_readonly(cls):
        """以只读方式打开共享内存"""
        return mmap.mmap(-1, cls.SHARED_MEMORY_SIZE,
                         tagname=cls.SHARED_MEMORY_NAME,
                         access=mmap.ACCESS_READ)

    @staticmethod
    def read_flag(shmem):
        """从共享内存读取标志"""
        shmem.seek(0)
        data = shmem.read(4)
        return struct.unpack('I', data)[0]

    @staticmethod
    def write_flag(shmem, value):
        """向共享内存写入标志"""
        shmem.seek(0)
        shmem.write(struct.pack('I', value))
        shmem.flush()  # 确保立即写入