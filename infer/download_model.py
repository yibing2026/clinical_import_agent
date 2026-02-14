#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ModelScope 下载 Qwen3-8B 模型的脚本
运行环境：pmaid 账户下的 swift-env Conda 环境
"""
import os
import sys
from modelscope.hub.snapshot_download import snapshot_download
from modelscope.utils.constant import ModelFile

def download_qwen3_8b(save_dir: str, model_id: str = 'qwen/Qwen3-8B'):
    """
    下载 Qwen3-8B 模型到指定目录
    
    Args:
        save_dir: 模型保存路径（如 /home/pmaid/models/Qwen3-8B）
        model_id: ModelScope 上的模型 ID，Qwen3-8B 官方 ID 为 qwen/Qwen3-8B
    """
    # 检查保存目录，不存在则创建
    os.makedirs(save_dir, exist_ok=True)
    print(f"开始下载 Qwen3-8B 模型，保存路径：{save_dir}")

    try:
        # 核心下载函数
        # 参数说明：
        # - model_id: 模型在 ModelScope 的唯一标识
        # - cache_dir: 模型保存目录
        # - revision: 模型版本（默认最新）
        # - ignore_file_pattern: 忽略不需要的文件（可选）
        snapshot_download(
            model_id=model_id,
            cache_dir=save_dir,
            revision='master',
            # 可选：忽略大文件校验（加速下载），如需完整下载可注释该行
            # ignore_file_pattern=['*.bin', '*.safetensors']
        )
        
        # 验证关键文件是否下载成功
        key_files = [
            os.path.join(save_dir, model_id, 'config.json'),
            os.path.join(save_dir, model_id, 'model.safetensors.index.json')
        ]
        missing_files = [f for f in key_files if not os.path.exists(f)]
        if missing_files:
            print(f"警告：以下关键文件未下载完成：{missing_files}")
        else:
            print("✅ Qwen3-8B 模型下载完成！")
            print(f"模型完整路径：{os.path.join(save_dir, model_id)}")
    
    except Exception as e:
        print(f"❌ 下载失败：{str(e)}")
        sys.exit(1)

if __name__ == '__main__':
    # 配置模型保存路径（建议放在 pmaid 账户家目录下）
    MODEL_SAVE_DIR = "/home/pmaid/models"  # 可根据需要修改
    # 执行下载
    download_qwen3_8b(save_dir=MODEL_SAVE_DIR)
