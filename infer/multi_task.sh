# source /home/HPCBase/tools/module-5.2.0/init/profile.sh
# module use /home/HPCBase/modulefiles/
# module purge
# module load compilers/cuda/11.6.0
# module load compilers/gcc/9.3.0
# module load libs/cudnn/8.6.0_cuda11
# module load libs/nccl/2.18.3_cuda11

# source /home/HPCBase/tools/module-5.2.0/init/profile.sh
# module use /home/HPCBase/modulefiles/
# module purge
# module load compilers/cuda/11.8.0
# module load libs/cudnn/8.6.0_cuda11
# module load libs/nccl/2.18.3_cuda11
# module load compilers/gcc/12.3.0

#!/bin/bash
trap 'kill -- -$$ 2>/dev/null' EXIT
export NCCL_IB_HCA=mlx5_0:1,mlx5_1:1,mlx5_2:1,mlx5_3:1
export NCCL_IB_DISABLE=0
export NCCL_SOCKET_IFNAME=eth0
export NCCL_IB_GID_INDEX=3
export NCCL_IB_TIMEOUT=23
export NCCL_IB_RETRY_CNT=7
export NCCL_DEBUG=INFO
export NCCL_ASYNC_ERROR_HANDLING=1
export CUDA_LAUNCH_BLOCKING=0
export FI_PROVIDER="efa"
export FI_EFA_USE_DEVICE_RDMA=1

# source /home/share/huadjyin/home/lishaoshuai/miniconda3/etc/profile.d/conda.sh
#source ~/.bashrc
#source /home/HPCBase/tools/module-5.2.0/init/profile.sh
#module use /home/HPCBase/modulefiles/
#module load compilers/gcc/14.2.0
#module load libs/nccl/2.16.5-1_cuda11.8
#module load compilers/cuda/11.8.0
source /home/HPCBase/tools/module-5.2.0/init/profile.sh
module purge
module use /home/HPCBase/modulefiles/
module load compilers/cuda/11.6.0
source /home/share/huadjyin/home/s_qinhua2/01software/miniconda3/etc/profile.d/conda.sh
conda activate qwen3


# 配置 nnodes, node_rank, master_addr
NNODES=$1
HOSTFILE=$2
HOST=`hostname`

flock -x ${HOSTFILE} -c "echo ${HOST} >> ${HOSTFILE}"
MASTER_IP=`head -n 1 ${HOSTFILE}`
echo "Master IP: ${MASTER_IP}"

HOST_RANK=`sed -n "/${HOST}/=" ${HOSTFILE}`
let NODE_RANK=${HOST_RANK}-1

DISTRIBUTED_ARGS="
    --nproc_per_node 4\
    --nnodes $NNODES \
    --node_rank $NODE_RANK \
    --master_addr $MASTER_IP \
    --master_port 30342
 "
echo $DISTRIBUTED_ARGS
echo "
torchrun.sh ---------------
NNODES=${NNODES},
HOST=${HOST},
HOSTFILE=${HOSTFILE},
MASTER_IP=${MASTER_IP},
HOST_RANK=${HOST_RANK},
NODE_RANK=${NODE_RANK}
---------------------------"

# 获取每节点的 GPU 数量
NUM_GPU_PER_NODE=$(nvidia-smi -L | wc -l)

if [ -z "$NUM_GPU_PER_NODE" ] || [ "$NUM_GPU_PER_NODE" -eq 0 ]; then
    echo "No GPUs detected on node $HOST"
    exit 1
fi

echo "Current Node: ${HOST}"
echo "Number of GPUs per node: ${NUM_GPU_PER_NODE}"
echo "Number of Nodes: ${NNODES}"
echo "Current Node Rank: ${NODE_RANK}"


# ===================== 你的 swift sft 任务 =====================
nproc_per_node=4
NPROC_PER_NODE=$nproc_per_node \
MASTER_PORT=29500 \
CUDA_VISIBLE_DEVICES=0,1,2,3 \
python /home/share/huadjyin/home/s_qinhua2/01software/miniconda3/envs/qwen3/bin/swift sft \
 --model_type qwen3 \
 --model /home/share/huadjyin/home/s_qinhua2/02code/guozhihan/InfectModel/model/Qwen/Qwen3-8B \
 --dataset /home/share/huadjyin/home/s_qinhua2/02code/guozhihan/InfectModel/data/renjiTrainAll.jsonl \
 --output_dir /home/share/huadjyin/home/s_qinhua2/02code/guozhihan/InfectModel/g_finetune/output \
 --num_train_epochs 2 \
 --max_length 1024 \
 --gradient_checkpointing true \
 --per_device_train_batch_size 1 \
 --eval_steps 1000 \
 --train_type lora \
 --lora_rank 8\
 --save_strategy epoch \
 --save_total_limit -1 \
 --logging_steps 10 \
 --save_only_model False >> /home/share/huadjyin/home/s_qinhua2/02code/guozhihan/InfectModel/g_finetune/log/multi_task/ganran_linchuang_mianyi_train.log 2>&1

echo "[DONE] $(date) swift sft finished, exit_code=$?" >> /path/to/ganran_linchuang_mianyi_train.log





rc=$?
echo "[EXIT] swift sft exit code: ${rc}" >> /home/share/huadjyin/home/s_qinhua2/02code/guozhihan/InfectModel/g_finetune/log/multi_task/ganran_linchuang_mianyi_train.log
exit $rc