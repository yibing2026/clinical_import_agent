#!/usr/bin/env python
"""Quick start script for the Clinical Import Agent."""

import sys
import subprocess
from pathlib import Path

def main():
    """Start the application."""
    project_root = Path(__file__).parent

    print("=" * 60)
    print("🏥 临床数据导入 Agent - 启动中...")
    print("=" * 60)

    # Check if .env exists
    env_file = project_root / ".env"
    env_example = project_root / ".env.example"

    if not env_file.exists():
        print("\n⚠️  .env 文件不存在！")
        if env_example.exists():
            print(f"   请复制 {env_example} 到 {env_file}")
            print(f"   并配置 LLM API 密钥\n")
        sys.exit(1)

    # Create necessary directories
    upload_dir = project_root / "uploads"
    program_cache_dir = project_root / "program_cache"
    upload_dir.mkdir(exist_ok=True)
    program_cache_dir.mkdir(exist_ok=True)

    print("\n✅ 环境检查通过")
    print(f"\n📁 上传目录: {upload_dir}")
    print(f"📁 程序缓存: {program_cache_dir}")

    print("\n🚀 启动服务器...")
    print("   访问地址: http://localhost:8000")
    print("   API 文档: http://localhost:8000/docs")
    print("\n按 Ctrl+C 停止服务\n")

    # Start uvicorn
    try:
        subprocess.run([
            sys.executable, "-m", "uvicorn",
            "clinical_import_agent.main:app",
            "--reload",
            "--host", "0.0.0.0",
            "--port", "8000",
        ], cwd=project_root / "src")
    except KeyboardInterrupt:
        print("\n\n👋 服务已停止")
        sys.exit(0)

if __name__ == "__main__":
    main()
