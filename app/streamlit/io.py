import random
from PIL import Image
import streamlit as st
import time
import requests
import json
import os
import tarfile
import pandas as pd
import pymysql
import queue
import threading
from datetime import datetime
import socket
from concurrent.futures import ThreadPoolExecutor, as_completed
import math
from openai import OpenAI

st.markdown("""
<style>
/* 1. 干掉右上 Deploy 按钮 */
#MainMenu {visibility: hidden;}
header {visibility: hidden;}

/* 2. 统一字体与按钮圆角 */
html, body, [class*="css"] {font-family: "Inter", sans-serif;}
.stButton>button {border-radius: 12px; height: 3em; width: 100%;}

/* 3. 表格隔行变色 */
table {border-collapse: collapse;}
tr:nth-child(even) {background-color: #f7f9fc;}
</style>
""", unsafe_allow_html=True)
st.set_page_config(page_title="PMSEQ", layout="wide", page_icon="./logo.png")

# TODO 执行 cd .\ganran\streamlit\web\
# TODO 执行 streamlit run .\生信进报告出.py --server.port 8092
# TODO 执行 streamlit run streamlit.py --server.address 0.0.0.0 --server.port 8092
ip = "10.227.5.117"
ports = [8004]
model_name = "checkpoint-479660"
max_tokens = 2  # 最大输出
max_pool = 20
sample_table = "sample_tmp"
pathogen_table = "pathogen_tmp"
# 创建消息队列
message_queue = queue.Queue(maxsize=50)
result_queue = queue.Queue()


def mysql():
    # 连接到MySQL数据库的函数，添加超时处理
    try:
        db = pymysql.connect(
            host="10.49.55.8",
            port=8084,
            user="root",
            password="Hello,123",
            database="ganran",
            connect_timeout=10,  # 连接超时10秒
            read_timeout=30,     # 读取超时30秒
            write_timeout=30,    # 写入超时30秒
        )
        return db
    except Exception as e:
        print(f"MySQL连接失败: {e}")
        return None


# 初始化OpenAI客户端 - 使用本地ollama提供的qwen3:32b
client = OpenAI(
    api_key="ollama",  # ollama不需要真实的API key
    base_url="http://localhost:11434/v1",
)
dingzhiMap = {
    "FC_ascitesD": "FC_ascites",
    "FC_ascitesR": "FC_ascites",
    "bloodD": "blood_dna",
    "FC_bloodD": "blood_dna",
    "bloodR": "blood_rna",
    "FC_bloodR": "blood_rna",
    "csfD": "csf_dna",
    "FC_csfD": "csf_dna",
    "csfR": "csf_rna",
    "FC_csfR": "csf_rna",
    "FC_hydrothoraxD": "FC_hydrothorax",
    "FC_hydrothoraxR": "FC_hydrothorax",
    "balfD": "balf",
    "balfR": "balf",
    "sputumD": "balf",
    "sputumR": "balf",
}
dingzhiResultMap = {
    "背景菌": "是",
    "非人体共生菌": "不是",
    "呼吸道定植菌": "不是",
    "非呼吸道定植菌": "不是",
}
balfResultMap = {
    "呼吸道定植菌": "是",
    "非呼吸道定植菌": "不是",
}
zhikongMap = {
    0: "无",
    1: "有",
    2: "有",
}
typeMap = {
    "bac": "细菌",
    "fungi": "真菌",
    "parasite": "寄生虫",
    "virus": "病毒",
}


def string(s):
    if s == None:
        return ""
    else:
        return str(s)


# 版本检查
if not hasattr(st, "rerun"):
    st.error("需要Streamlit 1.23.0或更高版本，请升级后运行")
    st.stop()

# 初始化session状态
if "data" not in st.session_state:
    st.session_state.update(
        {
            "data": None,
            "filtered_data": None,
            "selected_vars": None,
            "report": "",
            "current_step": 0,
            "chat_history": [{"role": "system", "content": ""}],
            "agree_acmg": False,
            "patient_phenotype": "",
            "taskId": "",
            "csnv_list": [],
            "cur_list": [],
            "csnvIds": [],
            "total": 0,
            "conversation_id": None,
        }
    )

# # 加载logo
try:
    logo = Image.open("./logo.png")
except FileNotFoundError:
    st.error("未找到logo文件，请确认存在./logo.png文件")
    st.stop()

phenotype_map = {}
clean_map = {}
chat_map = {}


# 侧边栏布局
with st.sidebar:
    # 展示logo
    st.image(logo, use_container_width=True)
    st.write("")
    # 展示标题
    uploaded_file = st.file_uploader("读取mNGS结果", type=["tar.gz"])
    # 读取患者临床信息的excel
    clinical_file = st.file_uploader("读取患者临床信息.xlsx", type=["xlsx"])
    # # 添加下载示例Excel文件的按钮
    # if os.path.exists("sample.xlsx"):
    #     with open("sample.xlsx", "rb") as file:
    #         st.download_button(
    #             label="下载示例Excel文件",
    #             data=file,
    #             file_name="sample.xlsx",
    #             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    #         )
    # else:
    #     st.warning("示例文件 sample.xlsx 未找到")
    # 勾选
    # agree_acmg = st.checkbox("是否覆盖旧数据")
    # st.session_state.agree_acmg = agree_acmg
    st.session_state.agree_acmg = False
    # 发起流程按钮
    process_button = st.button("开始处理")


def save_data(table, type, df, sample):
    try:
        db = None
        cursor = None
        db = mysql()
        if db is None:
            print(f"MySQL连接失败，跳过保存数据到{table}")
            return
        cursor = db.cursor()
        # 判断样本编号是否已经存在
        if table == pathogen_table:
            cursor.execute(
                f"SELECT * FROM `{table}` WHERE `UUID` = '{sample}' AND `type` = '{type}' LIMIT 1"
            )
            if cursor.fetchone():
                if not st.session_state.agree_acmg:
                    return
                cursor.execute(
                    f"DELETE FROM `{table}` WHERE `UUID` = '{sample}' AND `type` = '{type}'"
                )
        elif table == sample_table:
            chip = sample.split("-")[0]
            lane = sample.split("-")[1]
            for i in df["Sample"]:
                cursor.execute(
                    f"SELECT * FROM `{table}` WHERE `UUID` = '{f'{chip}-{lane}-{i}'}' LIMIT 1"
                )
                if cursor.fetchone():
                    if not st.session_state.agree_acmg:
                        return
                    cursor.execute(
                        f"DELETE FROM `{table}` WHERE `UUID` = '{f'{chip}-{lane}-{i}'}'"
                    )
        cols = "`, `".join(df.columns)
        for _, row in df.iterrows():
            values = ", ".join(
                [
                    (
                        f"'{pymysql.converters.escape_string(str(value))}'"
                        if isinstance(value, str)
                        else ("NULL" if value is None else str(value))
                    )
                    for value in row
                ]
            )
            insert_query = f"INSERT INTO `{table}` (`{cols}`) VALUES ({values});"
            cursor.execute(insert_query)
        # 提交数据
        db.commit()
    except Exception as e:
        print(f"Error save_data {table} {type} {sample}: {e}")
        if db is not None:
            db.rollback()
    finally:
        if cursor is not None:
            cursor.close()
        if db is not None:
            db.close()


def update_data(table, df, sample):
    insert_query = ""
    try:
        db = None
        cursor = None
        db = mysql()
        if db is None:
            print(f"MySQL连接失败，跳过更新数据到{table}")
            return
        cursor = db.cursor()
        cols = "`, `".join(df.columns)
        for _, row in df.iterrows():
            values = ", ".join(
                [
                    (
                        f"'{pymysql.converters.escape_string(str(value))}'"
                        if isinstance(value, str)
                        else ("NULL" if value is None or pd.isna(value) else str(value))
                    )
                    for value in row
                ]
            )
            update_values = ", ".join(
                [f"`{col}` = VALUES(`{col}`)" for col in df.columns]
            )
            insert_query = f"""
                INSERT INTO `{table}` (`{cols}`)
                VALUES ({values})
                ON DUPLICATE KEY UPDATE {update_values};
            """
            cursor.execute(insert_query)
        # 提交数据
        db.commit()
    except Exception as e:
        print(insert_query)
        print(f"Error update_data {sample}: {e}")
        if db is not None:
            db.rollback()
    finally:
        if cursor is not None:
            cursor.close()
        if db is not None:
            db.close()


def process_pathogen(type, tar, member, chipNo, laneNo):
    # 使用pandas读取Excel表格
    f = tar.extractfile(member)
    df = pd.read_excel(f, engine="openpyxl")
    # Title的#Sample替换成Sample
    df.rename(columns={df.columns[0]: "Sample"}, inplace=True)
    # 修改Sample
    sample = member.name.split("/")[1].split(".")[0]
    df["UUID"] = f"{chipNo}-{laneNo}-{sample}"
    df["type"] = type
    df["Chip"] = chipNo
    df["Lane"] = laneNo
    # 将所有的 "-" 替换为 None
    df.replace("-", None, inplace=True)
    # virus表头转换
    if type == "virus":
        df.rename(columns={"SpeLatin": "GenusLatin"}, inplace=True)
        df.rename(columns={"SpeChi": "GenusChi"}, inplace=True)
        df.rename(columns={"SDS_SMRN": "SDG_SMRN"}, inplace=True)
        df.rename(columns={"S_Re_Abu": "Genus_Re_Abu"}, inplace=True)
        df.rename(columns={"S_MRN": "G_MRN"}, inplace=True)
        df.rename(columns={"S_SMRN": "G_SMRN"}, inplace=True)
        df.rename(columns={"SDS_MRN": "SDG_MRN"}, inplace=True)
        df.rename(columns={"S_Abs_Abu": "Genus_Abs_Abu"}, inplace=True)
    # TODO 排序
    df["SDG_SMRN_Rank"] = None
    df["SDLatin_smrn_Rank"] = None
    GenusLatin, SDG_SMRN_Rank, SDLatin_smrn_Rank = "", 0, 0
    for index, row in df.iterrows():
        # 若出现新的属，重置
        if GenusLatin != row["GenusLatin"]:
            SDG_SMRN_Rank += 1
            SDLatin_smrn_Rank = 0
            GenusLatin = row["GenusLatin"]
        SDLatin_smrn_Rank += 1
        df.loc[index, "SDG_SMRN_Rank"] = SDG_SMRN_Rank
        df.loc[index, "SDLatin_smrn_Rank"] = SDLatin_smrn_Rank
    # 将数据插入到MySQL中
    save_data(pathogen_table, type, df, f"{chipNo}-{laneNo}-{sample}")


def process_sample(type, tar, member, chipNo, laneNo, version=None):
    # 使用pandas读取Excel表格
    f = tar.extractfile(member)
    df = pd.read_excel(f, engine="openpyxl")
    # Title的#Sample替换成Sample
    df.rename(columns={"#Sample": "Sample"}, inplace=True)
    # 拿第一个Sample的值验证存在
    sample = df.iloc[0, 0]
    # 新增一列UUID，取每一行的Sample
    df["UUID"] = df["Sample"].apply(lambda x: f"{chipNo}-{laneNo}-{x}")
    df["type"] = ""
    # 将所有的 "-" 替换为 None
    df.replace("-", None, inplace=True)
    df.replace("无", None, inplace=True)
    df.replace("NA", None, inplace=True)
    df.replace("、", None, inplace=True)
    df.replace("—", None, inplace=True)
    df.replace(".", None, inplace=True)
    if type == "sample":
        # 将数据插入到MySQL中
        df["version"] = version
        save_data(sample_table, "", df, f"{chipNo}-{laneNo}-{sample}")
        return [f"{chipNo}-{laneNo}-{i}" for i in df["Sample"]]
    if type == "clinic":
        # 更新数据
        update_data(sample_table, df, f"{chipNo}-{laneNo}-{sample}")
        return []


def process_info(tar, member, chipNo, laneNo):
    # 使用pandas读取Excel表格
    f = tar.extractfile(member)
    df = pd.read_excel(f, engine="openpyxl")
    sample = member.name.split("/")[1].split(".")[0]
    try:
        db = None
        cursor = None
        db = mysql()
        if db is None:
            print(f"MySQL连接失败，跳过处理信息 {member.name}")
            return
        cursor = db.cursor()
        # 处理每行数据
        for _, row in df.iterrows():
            if row.iloc[1] == "":
                continue
            elif row.iloc[1] == "bac":
                Latin = "_".join(row.iloc[7].split(" "))
                query = f"UPDATE {pathogen_table} SET `Flag` = 1 WHERE `UUID` = %s AND `Latin` = %s"
                cursor.execute(query, (f"{chipNo}-{laneNo}-{sample}", Latin))
            elif row.iloc[1] == "fungi":
                Latin = "_".join(row.iloc[7].split(" "))
                query = f"UPDATE {pathogen_table} SET `Flag` = 1 WHERE `UUID` = %s AND `Latin` = %s"
                cursor.execute(query, (f"{chipNo}-{laneNo}-{sample}", Latin))
            elif row.iloc[1] == "parasite":
                Latin = "_".join(row.iloc[7].split(" "))
                query = f"UPDATE {pathogen_table} SET `Flag` = 1 WHERE `UUID` = %s AND `Latin` = %s"
                cursor.execute(query, (f"{chipNo}-{laneNo}-{sample}", Latin))
            elif row.iloc[1] == "virus":
                SpeLatin = "_".join(row.iloc[4].split(" "))
                query = f"UPDATE {pathogen_table} SET `Flag` = 1 WHERE `UUID` = %s AND `GenusLatin` = %s"
                cursor.execute(query, (f"{chipNo}-{laneNo}-{sample}", SpeLatin))
            elif row.iloc[1] == "envlist_bac":
                Latin = "_".join(row.iloc[7].split(" "))
                query = f"UPDATE {pathogen_table} SET `Flag` = 2 WHERE `UUID` = %s AND `Latin` = %s"
                cursor.execute(query, (f"{chipNo}-{laneNo}-{sample}", Latin))
            elif row.iloc[1] == "envlist_fungi":
                Latin = "_".join(row.iloc[7].split(" "))
                query = f"UPDATE {pathogen_table} SET `Flag` = 2 WHERE `UUID` = %s AND `Latin` = %s"
                cursor.execute(query, (f"{chipNo}-{laneNo}-{sample}", Latin))
        # 提交数据
        db.commit()
    except Exception as e:
        print(f"Error process_info {member.name} {chipNo}-{laneNo}-{sample}: {e}")
        if db is not None:
            db.rollback()
    finally:
        if cursor is not None:
            cursor.close()
        if db is not None:
            db.close()


def process_zhikong(Chip, Lane, uuidList):
    db = mysql()
    if db is None:
        print(f"MySQL连接失败，跳过处理质控信息")
        return
    cursor = db.cursor(pymysql.cursors.DictCursor)
    for uuid in uuidList:
        cursor.execute(
            f"SELECT COUNT(*) AS count FROM {sample_table} WHERE Chip = '{Chip}' AND StypeChinese LIKE '%阴性质控品%'"
        )
        tmp = cursor.fetchone()["count"]
        if tmp > 0:
            tmp = 1
        cursor.execute(
            f"UPDATE {sample_table} SET `zhikong` = {tmp} WHERE `UUID` = '{uuid}'"
        )
    db.commit()
    # 关闭连接
    cursor.close()
    db.close()


def process_uuid(uuid):
    db = mysql()
    if db is None:
        print(f"MySQL连接失败，跳过处理UUID {uuid}")
        # 当MySQL不可用时，创建模拟数据以继续执行模型识别
        message_queue.put(
            {
                "UUID": uuid,
                "患者信息": {
                    "样本类型": "未知",
                    "年龄": "未知",
                    "性别": "未知",
                    "临床表型": "未知",
                    "医生诊断": "未知",
                    "抗感染药物": "未知",
                    "送样类型": "未知",
                    "测序内容": "未知"
                },
                "Sample": uuid,
                "data": {
                    "messages": [
                        {
                            "role": "system",
                            "content": "请你扮演一个感染病分析师，结合患者的临床表型，通过分析患者体液内病原的基因组下一代测序（Next-Generation Sequencing, NGS）数据，找到可能导致患者临床表型的病原。病原可能存在4种类型：细菌(bac)、真菌(fungi)、寄生虫(parasite)和病毒(virus)。",
                        },
                        {
                            "role": "user",
                            "content": "由于无法访问数据库，无法获取详细的病原信息。请基于一般医学知识进行分析。",
                        },
                        {
                            "role": "assistant",
                            "content": "自动化判断结果为：不确定。",
                        },
                        {
                            "role": "user",
                            "content": "患者信息为：未知。病原的致病信息为：未知。实验过程中引入的背景病原与患者临床表型无关，请结合患者的临床信息与病原的致病信息，分析出该病原是否导致患者的临床表型，请回答：无害、背景或有害。",
                        },
                    ],
                    "UUID": uuid,
                    "Latin": "Unknown",
                    "Chinese": "未知病原",
                    "Flag": "不确定",
                    "属排名": 0,
                    "种排名": 0,
                    "Chip": "Unknown",
                    "Lane": "Unknown",
                    "Sample": uuid,
                    "type": "unknown",
                    "StypeChinese": "未知",
                    "是否定植": "不确定",
                    "是否有阴控": "无",
                    "阴控检出个数": 0,
                    "是否有表型": "否",
                    "病原信息": "未知",
                    "检出序列数": 0,
                    "丰度": 0,
                    "G_MRN": 0,
                },
            }
        )
        return
    cursor = db.cursor(pymysql.cursors.DictCursor)
    # 选出数据集
    cursor.execute(
        f"SELECT Chip, Lane, Sample, Stype, StypeChinese, Atype, Gender, Age, Symptom, Diagnose, AntiInfectiveDrugs, zhikong FROM {sample_table} WHERE UUID = '{uuid}' LIMIT 1"
    )
    task = cursor.fetchone()
    res = []
    Stype = task["Stype"]
    Chip = task["Chip"]
    Lane = task["Lane"]
    # 处理pathogen
    cursor.execute(
        f"SELECT pathogen.UUID, pathogen.type, pathogen.Flag, pathogen.Label, pathogen.Latin, pathogen.Chinese, pathogen.CovRate, pathogen.GenusLatin, pathogen.GenusChi, pathogen.SDLatin_smrn, pathogen.SDLatin_smrn_Rank, pathogen.SDG_SMRN, pathogen.SDG_SMRN_Rank, pathogen.Latin_Re_Abu, pathogen.Genus_Re_Abu, pathogen.Depth_Ratio, pathogen.Shannon_index, pathogen.Gram, pathogen.LatinID, pathogen.Sample, pathogen.G_MRN, anno.Description FROM {pathogen_table} AS pathogen LEFT JOIN anno ON pathogen.LatinID = anno.NameID WHERE pathogen.UUID = '{uuid}'"
    )
    pathogen_list = []
    pathogen_list.extend(cursor.fetchall())
    # 若DR类型的-D报告，需补充RNA病毒
    if task["Atype"] == "DR" and uuid[-1] == "D":
        cursor.execute(
            f"SELECT pathogen.UUID, pathogen.type, pathogen.Flag, pathogen.Label, pathogen.Latin, pathogen.Chinese, pathogen.CovRate, pathogen.GenusLatin, pathogen.GenusChi, pathogen.SDLatin_smrn, pathogen.SDLatin_smrn_Rank, pathogen.SDG_SMRN, pathogen.SDG_SMRN_Rank, pathogen.Latin_Re_Abu, pathogen.Genus_Re_Abu, pathogen.Depth_Ratio, pathogen.Shannon_index, pathogen.Gram, pathogen.LatinID, pathogen.Sample, pathogen.G_MRN, anno.Description FROM {pathogen_table} AS pathogen LEFT JOIN anno ON pathogen.LatinID = anno.NameID WHERE type = 'virus' AND pathogen.UUID = '{uuid[:-1]+'R'}'"
        )
        pathogen_list.extend(cursor.fetchall())
    # 处理信息
    for i in pathogen_list:
        # 补充阴控
        if i.get("zhikong") == 0:
            i["back"] = "不确定"
        else:
            cursor.execute(
                f"SELECT SDLatin_smrn FROM {pathogen_table} WHERE Chip = %s AND Latin = %s AND Sample LIKE %s",
                (Chip, i.get("Latin"), "%ZK%"),
            )
            SDLatin_smrn = cursor.fetchone()
            if SDLatin_smrn:
                i["back"] = SDLatin_smrn["SDLatin_smrn"]
            else:
                i["back"] = 0
        # 同批次检出
        cursor.execute(
            f"SELECT COUNT(*) AS count FROM {pathogen_table} WHERE Chip = %s AND Latin = %s",
            (Chip, i.get("Latin")),
        )
        i["tongpi"] = cursor.fetchone()["count"] - 1
        # 定植菌列表
        i["dingzhi"] = "不确定"
        dingzhiType = dingzhiMap.get(string(Stype) + uuid[-1])
        if dingzhiType:
            cursor.execute(
                "SELECT result FROM colonizing_bacteria WHERE type = %s AND LatinID = %s",
                (dingzhiType, i.get("LatinID")),
            )
            tmp = cursor.fetchone()
            if tmp:
                if dingzhiType == "balf":
                    i["dingzhi"] = balfResultMap.get(tmp["result"])
                else:
                    i["dingzhi"] = dingzhiResultMap.get(tmp["result"])
        # 补充患者临床信息
        clinical = "是"
        if not task["Symptom"] and not task["Diagnose"]:
            clinical = "否"
        i["StypeChinese"] = task["StypeChinese"]
        i["Atype"] = task["Atype"]
        i["Gender"] = task["Gender"]
        i["Age"] = task["Age"]
        i["Symptom"] = task["Symptom"]
        i["Diagnose"] = task["Diagnose"]
        i["AntiInfectiveDrugs"] = task["AntiInfectiveDrugs"]
        i["Chip"] = Chip
        i["Lane"] = Lane
        i["是否有阴控"] = zhikongMap.get(task["zhikong"])
        i["是否有表型"] = clinical
        res.append(i)
    flag_dic = {
        0: "无害",
        1: "有害",
        2: "背景",
    }
    gram_dic = {
        "": "",
        None: "",
        "G+": "阳性",
        "G-": "阴性",
        "Gram-variable": "不确定",
    }
    for i in res:
        pathogen_info = {
            "类型": string(i["type"]),
            "种-拉丁名": string(i["Latin"]),
            "种-中文名": string(i["Chinese"]),
            "属-拉丁名": string(i["GenusLatin"]),
            "属-中文名": string(i["GenusChi"]),
        }
        patient_info = {
            "样本类型": string(i["StypeChinese"]),
            "年龄": string(i["Age"]),
            "性别": string(i["Gender"]),
            "临床表型": string(i["Symptom"]),
            "医生诊断": string(i["Diagnose"]),
            "抗感染药物": string(i["AntiInfectiveDrugs"]),
        }
        gram = gram_dic.get(i.get("Gram", ""), "")
        back = "从未被判断成背景病原"
        cursor.execute(
            "SELECT COUNT(CASE WHEN Label = 1 THEN 1 END) AS Label_1_Count, COUNT(CASE WHEN Label = 2 THEN 1 END) AS Label_2_Count FROM pathogen WHERE Latin = %s",
            (i["Latin"]),
        )
        tmp = cursor.fetchone()
        if tmp is not None:
            back = f'被判断成背景病原{tmp["Label_2_Count"]}次，被判断成有害病原{tmp["Label_1_Count"]}次'
            # back += f'，被判断成无害病原{tmp_back["0"]}次'
        # json_list.append(

        # )
        patient_info["送样类型"] = task["StypeChinese"]
        patient_info["测序内容"] = task["Atype"]
        message_queue.put(
            {
                "UUID": uuid,
                "患者信息": patient_info,
                "Sample": task["Sample"],
                "data": {
                    "messages": [
                        {
                            "role": "system",
                            "content": "请你扮演一个感染病分析师，结合患者的临床表型，通过分析患者体液内病原的基因组下一代测序（Next-Generation Sequencing, NGS）数据，找到可能导致患者临床表型的病原。病原可能存在4种类型：细菌(bac)、真菌(fungi)、寄生虫(parasite)和病毒(virus)。",
                        },
                        {
                            "role": "user",
                            "content": f'病原基本信息：{pathogen_info}。\n检出信息如下：\n种-检出序列数：{string(i["SDLatin_smrn"])}。数值越大则代表该病原在患者的样本中浓度越高，该病原真实存在的可能性越大，病原所属的属-检出序列数为{string(i["SDG_SMRN"])}。\n覆盖率：{string(i["CovRate"])}。代表该病原的全部基因有多大的比例被检测到，数值越接近1代表该病原真实存在的可能性越大。\n革兰氏染色：{gram}。仅细菌类型的病原有此结果，用以区分革兰氏阳性菌和革兰氏阴性菌。\n种-丰度：{string(i["Latin_Re_Abu"])}。代表当前样本检测出的序列中，该病原在全部同属病原中所占的比例，数值越接近100代表该病原越重要，所属的属-丰度为{string(i["Genus_Re_Abu"])}。\n检出个数均衡程度：{string(i["Depth_Ratio"])}。代表该病原的理论覆盖深度与实际深度的比值，数值越接近1，则可信度越高。\n检出分布均衡程度：{string(i["Shannon_index"])}。代表检出的序列在该病原全基因组上的分布情况，数值越接近1，则可信度越高。\n实验过程中可能引入背景病原，即有些大量存在的病原未必是致病病原，该病原历史上{back}。该病原所在的属的排序为：{string(i["SDG_SMRN_Rank"])}，所在的种的排序为：{string(i["SDLatin_smrn_Rank"])}，这两种排序对自动化判断结果有很大的参考价值。请根据以上信息，判断该病原是否有害，请回答：无害、背景或有害。',
                        },
                        {
                            "role": "assistant",
                            "content": f'自动化判断结果为：{flag_dic[i["Flag"]]}。',
                        },
                        {
                            "role": "user",
                            "content": f'患者信息为：{patient_info}。\n病原的致病信息为：{string(i["Description"])}\n实验过程中引入的背景病原与患者临床表型无关，请结合患者的临床信息与病原的致病信息，分析出该病原是否导致患者的临床表型，请回答：无害、背景或有害。',  # 病原信息后面不加中文句号，因为原文固定以中文句号结尾
                        },
                    ],
                    "UUID": uuid,
                    "Latin": i["Latin"],
                    "Chinese": i["Chinese"],
                    "Flag": flag_dic[i["Flag"]],
                    "属排名": i["SDG_SMRN_Rank"],
                    "种排名": i["SDLatin_smrn_Rank"],
                    "Chip": task["Chip"],
                    "Lane": task["Lane"],
                    "Sample": task["Sample"],
                    "type": i["type"],
                    "StypeChinese": i["StypeChinese"],
                    "是否定植": i["dingzhi"],
                    "是否有阴控": i["是否有阴控"],
                    "阴控检出个数": i["back"],
                    "是否有表型": i["是否有表型"],
                    "病原信息": i["Description"],
                    "检出序列数": i["SDLatin_smrn"],
                    "丰度": i["Latin_Re_Abu"],
                    "G_MRN": i["G_MRN"],
                },
            }
        )
    # 关闭连接
    cursor.close()
    db.close()


def check_port(address):
    tmp = address.split(":")
    host = tmp[0]
    port = int(tmp[1])
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((host, port))
        result = True  # 端口是可用的
    except socket.error as e:
        result = False  # 端口已被占用
    finally:
        sock.close()
    return result


def get_response(request_data, address):
    retry = 0
    while retry < 2:
        try:
            res = requests.post(
                f"http://{address}/v1/chat/completions",
                headers={"Content-Type": "application/json"},
                data=json.dumps(request_data),
                timeout=600,
            )
            return res
        except requests.exceptions.RequestException:
            retry += 1
            print("超时重试, retry")


def request(request_data, data, address):
    output_map = {}
    retry = 0
    while retry < 2:
        res = get_response(request_data, address)
        retry += 1
        output_map = {}
        try:
            output_map = res.json()
        except Exception as e:
            print(f"convert json failed. err {e}, request_data is {request_data}")
            return {}
        if "maximum" in res.text:
            print(f"ID: {data['Latin']}, maximum {res.text}")
            break

        if res.status_code != 200:
            if "message" in res.text:
                if "CUDA out of memory" in res.text:
                    print(
                        f"ID: {data['Latin']}, CUDA out of memory happen, retry {retry}, res {output_map}"
                    )
                    continue
                elif "maximum" in res.text:
                    print(f"ID: {data['Latin']},retry maximum res {output_map}")
                    break
        if "choices" in output_map and len(output_map["choices"]) > 0:
            break
        if "status_code" in output_map:
            if "maximum" in output_map.get("body"):
                print(f"ID: {data['Latin']}, res {output_map}")
                break
        if "message" in output_map and "max_tokens" in output_map["message"]:
            print(f"ID: {data['Latin']}, token error, res is {output_map}")
            break
        print(f"ID: {data['Latin']}, need to retry {retry}, res is {output_map}")
        time.sleep(random.choice([1, 2, 3]))

    return output_map


def producer(uuidList):
    for uuid in uuidList:
        process_uuid(uuid)


def query(data, address):
    try:
        request_data = {
            "model": model_name,
            "messages": data["messages"],
            "max_tokens": max_tokens,
            "temperature": 0,
            "logprobs": True,
        }
        output = ""
        output_map = {}
        retry = 0
        err_list = []
        while retry < 2:
            output_map = request(request_data, data, address)
            # 若回答是list则重试
            if isinstance(output_map, list):
                print("need retry, list output:" + str(output_map))
                retry += 1
                continue
            # 判断是否有回复
            if (
                output_map.get("choices")
                and len(output_map["choices"]) >= 1
                and "message" in output_map["choices"][0]
                and "content" in output_map["choices"][0]["message"]
            ):
                output = output_map["choices"][0]["message"]["content"]

            if output == "":
                # 回答为空，重问
                print(f"output blank")
            else:
                # 判断回答的格式规范
                if output == "有害" or output == "无害" or output == "背景":
                    break
            # print(f"need retry, output: {output}")
            err_list.append(output)
            retry += 1
        if retry == 2:
            print(f"2次失败，结果分别为：{err_list}")
        first_value = output_map["choices"][0]["logprobs"]["content"][0]
        dic = {
            "data": data,
            "content": output,
            "prob": math.exp(first_value["logprob"]),
        }
        return dic
    except Exception as e:
        print(f"error: {e}, data: {data}")
        return {"data": data, "content": "", "prob": 0.99}


def consumer(address):
    # 检查端口是否存在
    if check_port(address):
        print(f"{address}无进程，退出")
        return
    #
    while True:
        message = message_queue.get()  # 从队列中获取消息
        if message is None:  # 使用None作为结束信号
            break
        uuid = message["UUID"]
        j = message["data"]
        response = query(j, address)
        # print(f"{address}处理消息: {uuid}, json_list: {len(json_list)}")
        # time_s = datetime.now()
        # # 并发提问
        # with ThreadPoolExecutor(max_workers=5) as executor:
        #     futures = []
        #     for j in json_list:
        #         futures.append(executor.submit(query, j, address))
        #     response_list = []
        #     for future in as_completed(futures):
        #         response_list.append(future.result())
        # time_e = datetime.now()
        # print(
        #     f"taskId: {uuid}, 推理次数：{len(response_list)}，总耗时：{(time_e - time_s).seconds}秒，平均耗时：{((time_e - time_s).seconds)/(len(response_list)+1)}秒"
        # )
        message_queue.task_done()  # 完成一个任务
        # 保存
        result_queue.put(
            {
                "response": response,
                "Sample": message["Sample"],
                "患者信息": message["患者信息"],
            }
        )
        time.sleep(1)


def recorder(producer_thread, consumers):
    # 等待生产者线程结束
    producer_thread.join()
    # 生产者完成后，添加结束信号到队列中，通知消费者结束
    for _ in range(len(ports) * max_pool):
        message_queue.put(None)
    # 等待所有消费者线程结束
    for t in consumers:
        t.join()
    # 消费者完成后，添加结束信号到队列中，通知记录者结束
    result_queue.put(None)
    return


# 自定义JSON编码器，处理datetime对象
class DateTimeEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


def custom_sort(item):
    if item["prob"] is None:
        return "error prob is None"  # 将None视为最大值
    else:
        return item["prob"]


# 创建容器和进度条展示函数
def load_data(label, progress_sleep_time):
    with st.spinner(label):
        container = st.empty()
        with container:
            progress = st.progress(0)
            for i in range(101):
                time.sleep(progress_sleep_time)  # 模拟加载时间
                progress.progress(i)
        progress.empty()
        container.empty()  # 清除进度条和文本


# 主界面流程
if process_button and uploaded_file:
    st.cache_data.clear()  # 清除所有缓存
    # 判断uploaded_file是否为tar，拆分文件名
    file_name = uploaded_file.name
    chipNo = file_name.split(".")[0].split("-")[0]
    laneNo = file_name.split(".")[0].split("-")[1]
    version = ".".join(file_name.split(".")[2:5])
    uuidList = []
    # 主展示部分
    load_data("加载细菌数据...", 0.02)
    load_data("加载真菌数据...", 0.01)
    load_data("加载寄生虫数据...", 0.01)
    load_data("加载病毒数据...", 0.01)
    load_data("加载患者数据...", 0.02)
    # 读取压缩文件
    try:
        # 处理样本和病原信息
        with tarfile.open(fileobj=uploaded_file, mode="r:gz") as tar:
            # 遍历tar文件中的所有内容
            for member in tar.getmembers():
                if member.name.endswith("bac.final.anno.xlsx"):
                    process_pathogen("bac", tar, member, chipNo, laneNo)
                if member.name.endswith("fungi.final.anno.xlsx"):
                    process_pathogen("fungi", tar, member, chipNo, laneNo)
                if member.name.endswith("parasite.final.anno.xlsx"):
                    process_pathogen("parasite", tar, member, chipNo, laneNo)
                if member.name.endswith("virus.final.anno.xlsx"):
                    process_pathogen("virus", tar, member, chipNo, laneNo)
                if member.name.endswith("sample.info.xlsx"):
                    uuidList.extend(
                        process_sample("sample", tar, member, chipNo, laneNo, version)
                    )
        # 重置文件指针到文件开头
        uploaded_file.seek(0)
        # 处理临床和出列信息
        with tarfile.open(fileobj=uploaded_file, mode="r:gz") as tar:
            # 遍历tar文件中的所有内容
            for member in tar.getmembers():
                if member.name.endswith("clinic.info.xlsx"):
                    process_sample("clinic", tar, member, chipNo, laneNo)
                if member.name.endswith("NA.info.xlsx") or member.name.endswith(
                    "DR.info.xlsx"
                ):
                    process_info(tar, member, chipNo, laneNo)
        # 处理质控
        process_zhikong(chipNo, laneNo, uuidList)
    except Exception as e:
        st.error(f"读取文件失败，错误信息: {e}")
    phenotype_content = ""
    db = mysql()
    if db is None:
        st.warning("⚠️ 无法访问MySQL数据库，将跳过数据库查询步骤，直接进入模型识别环节")
        # 当MySQL不可用时，显示基本信息和提示
        st.markdown(
            "<h1 style='font-size: 36px; color: black;'>送检信息</h1>",
            unsafe_allow_html=True,
        )
        st.info("由于无法访问数据库，无法显示详细的送检信息")
        
        st.markdown(
            "<h1 style='font-size: 36px; color: black;'>病原信息</h1>",
            unsafe_allow_html=True,
        )
        st.info("由于无法访问数据库，无法显示详细的病原信息")
    else:
        cursor = db.cursor(pymysql.cursors.DictCursor)
        # # 展示送检信息
        st.markdown(
            "<h1 style='font-size: 36px; color: black;'>送检信息</h1>",
            unsafe_allow_html=True,
        )
        cursor.execute(
            f"SELECT Stype, StypeChinese, Atype, Gender, Age, Symptom, Diagnose, AntiInfectiveDrugs FROM {sample_table} WHERE UUID = '{uuidList[0]}' LIMIT 1"
        )
        task = cursor.fetchone()
        patientInfo = {
            "性别": task["Gender"],
            "年龄": task["Age"],
            "送样类型": task["StypeChinese"],
            "临床表型": string(task["Symptom"]) + string(task["Diagnose"]),
            "抗感染药物使用": task["AntiInfectiveDrugs"],
            "测序类型": task["Atype"],
        }
        # 创建 DataFrame，第一行是 key，第二行是 value
        df = pd.DataFrame([patientInfo])
        # 使用 streamlit 显示 DataFrame
        st.dataframe(df, hide_index=True)
        # 展示病原信息
        time.sleep(1)
        st.markdown(
            "<h1 style='font-size: 36px; color: black;'>病原信息</h1>",
            unsafe_allow_html=True,
        )
        cursor.execute(
            f"SELECT type, COUNT(*) AS count FROM {pathogen_table} WHERE UUID = '{uuidList[0]}' GROUP BY `type` ORDER BY `type` asc"
        )
        jianchu_list = cursor.fetchall()
        jianchuList = []
        for jianchu in jianchu_list:
            jianchuList.append(f'{typeMap.get(jianchu["type"])} {jianchu["count"]} 种')
        st.markdown(
            f"<h1 style='font-size: 18px; color: black;'>检出 {'，'.join(jianchuList)}</h1>",
            unsafe_allow_html=True,
        )
        # 创建 DataFrame，第一行是 key，第二行是 value
        df = pd.read_sql(
            f"SELECT pathogen.type AS 类型, pathogen.Latin AS 拉丁名, pathogen.Chinese 中文名, pathogen.CovRate AS 覆盖率, pathogen.Latin_smrn 序列数, pathogen.Latin_Re_Abu AS 相对丰度, pathogen.Depth_Ratio AS 深度比, pathogen.Shannon_index AS 分布熵值, anno.Description AS 病原描述 FROM {pathogen_table} AS pathogen LEFT JOIN anno ON pathogen.LatinID = anno.NameID WHERE pathogen.UUID = '{uuidList[0]}'",
            db,
        )
        # 使用 streamlit 显示 DataFrame
        st.dataframe(df, hide_index=True)
    # 等待患者临床信息
    time.sleep(1)
    st.markdown(
        "<h1 style='font-size: 36px; color: black;'>患者临床信息</h1>",
        unsafe_allow_html=True,
    )
    df_clinical = pd.read_excel(clinical_file)
    # 使用 streamlit 显示 DataFrame
    st.dataframe(df_clinical, hide_index=True, row_height=100)
    time.sleep(1)
    # 提示开始模型出列
    st.markdown(
        "<h1 style='font-size: 36px; color: black;'>GeneT 判断致病病原</h1>",
        unsafe_allow_html=True,
    )
    # 计时
    startTime = datetime.now()
    # 启动一个生产者线程
    producer_thread = threading.Thread(
        target=producer,
        args=(uuidList,),
    )
    producer_thread.start()
    # 创建并启动n个消费者线程
    consumers = []
    for port in ports:
        for _ in range(max_pool):
            t = threading.Thread(target=consumer, args=(ip + ":" + str(port),))
            t.start()
            consumers.append(t)
    # 启动一个后台结束线程
    recorder_thread = threading.Thread(
        target=recorder,
        args=(
            producer_thread,
            consumers,
        ),
    )
    recorder_thread.start()
    youhaiList, beijingList = [], []
    with st.spinner("模型推理..."):
        # 展示临时病原信息
        container_res = st.empty()
        progress_bar = st.progress(0)  # 初始化进度条
        total_count = 250  # 总数
        current_count = 0  # 当前进度
        wuhaiFlag = 0
        with container_res:
            while True:
                result = result_queue.get()  # 从队列中获取消息
                if result is None:  # 使用None作为结束信号
                    break
                # 展示检出病原信息
                response = result["response"]
                data = response["data"]
                if response["content"] == "有害":
                    container_res.markdown(
                        f'{data["Chinese"] if data["Chinese"] else data["Latin"]}：{response["content"]}'
                    )
                    youhaiList.append(response)
                elif response["content"] == "背景":
                    container_res.markdown(
                        f'{data["Chinese"] if data["Chinese"] else data["Latin"]}：{response["content"]}'
                    )
                    beijingList.append(response)
                else:
                    wuhaiFlag += 1
                    if wuhaiFlag == 10:
                        wuhaiFlag = 0
                        container_res.markdown(
                            f'{data["Chinese"] if data["Chinese"] else data["Latin"]}：{response["content"]}'
                        )
                # 更新进度条
                current_count += 1
                if current_count >= total_count:
                    total_count += 10
                progress_bar.progress(current_count / total_count)
        progress_bar.empty()
        container_res.empty()
    # 按照概率排序
    youhaiList = sorted(youhaiList, reverse=True, key=custom_sort)
    beijingList = sorted(beijingList, reverse=True, key=custom_sort)
    # 展示有害病原
    st.markdown(
        "<h1 style='font-size: 24px; color: black;'>GeneT 判断有害病原</h1>",
        unsafe_allow_html=True,
    )
    # 创建一个空的df，第一行的值分别为细菌、真菌、寄生虫和病毒
    columns = ["类型", "病原", "概率", "病原信息", "毒力", "耐药"]
    df = pd.DataFrame(columns=columns)
    # 补充毒力和耐药信息
    if db is not None:
        for response in youhaiList:
            data = response["data"]
            cursor.execute(
                f"SELECT Description FROM duli WHERE Latin = '{data['Latin']}' LIMIT 1"
            )
            result = cursor.fetchone()
            if result:
                response["毒力"] = result["Description"]
            else:
                response["毒力"] = None  # 或者设置一个默认值
            cursor.execute(
                f"SELECT Description FROM naiyao WHERE Latin = '{data['Latin']}' LIMIT 1"
            )
            result = cursor.fetchone()
            if result:
                response["耐药"] = result["Description"]
            else:
                response["耐药"] = None  # 或者设置一个默认值
    else:
        for response in youhaiList:
            response["毒力"] = "未知"
            response["耐药"] = "未知"
    # 填充 DataFrame
    for response in youhaiList:
        data = response["data"]
        new_row = pd.DataFrame(
            {
                "类型": [typeMap.get(data["type"])],
                "病原": [
                    f'{data["Chinese"] if data["Chinese"] else data["Latin"]}:{data["G_MRN"]}'
                ],
                "概率": [f'{response["prob"]:.2f}'],
                "病原信息": [data["病原信息"]],
                "毒力": [response["毒力"]],
                "耐药": [response["耐药"]],
            }
        )
        df = pd.concat([df, new_row], ignore_index=True)
    # 使用 streamlit 显示 DataFrame
    st.dataframe(df, hide_index=True)
    # 展示有害病原
    st.markdown(
        "<h1 style='font-size: 24px; color: black;'>GeneT 判断背景病原</h1>",
        unsafe_allow_html=True,
    )
    # 创建一个空的df，第一行的值分别为细菌、真菌、寄生虫和病毒
    columns = ["类型", "病原", "概率", "病原信息"]
    df = pd.DataFrame(columns=columns)
    # 填充 DataFrame
    for response in beijingList:
        data = response["data"]
        new_row = pd.DataFrame(
            {
                "类型": [typeMap.get(data["type"])],
                "病原": [
                    f'{data["Chinese"] if data["Chinese"] else data["Latin"]}:{data["G_MRN"]}'
                ],
                "概率": [f'{response["prob"]:.2f}'],
                "病原信息": [data["病原信息"]],
            }
        )
        df = pd.concat([df, new_row], ignore_index=True)
    # 使用 streamlit 显示 DataFrame
    st.dataframe(df, hide_index=True)
    # 治疗方案
    st.markdown(
        "<h1 style='font-size: 36px; color: black;'>临床决策建议</h1>",
        unsafe_allow_html=True,
    )
    # 开始判断用药
    if clinical_file:
        # 遍历每一行数据
        for index, row in df_clinical.iterrows():
            # 将行数据转换为字典
            row_dict = row.to_dict()
            row_dict["检出病原"] = ",".join(
                [
                    f'{response["data"]["Chinese"] if response["data"]["Chinese"] else response["data"]["Latin"]}:{response["data"]["G_MRN"]}'
                    for response in youhaiList
                ]
            )
            # 将字典转换为JSON格式，并确保中文字符不被转义
            prompt = json.dumps(row_dict, ensure_ascii=False, cls=DateTimeEncoder)
            # 创建聊天完成请求
            completion = client.chat.completions.create(
                model="qwen3:32b",
                # model="deepseek-r1",
                messages=[
                    {
                        "role": "system",
                        "content": """请你扮演一位经验丰富的临床感染病医生。我会为你提供以json格式呈现的患者各项信息，包括患者检出的病原体信息、临床症状和体征以及实验室检查结果等。你需要严格按照以下5个步骤进行输出：
1. 责任病原判断：分析每个检出的病原体的致病判断依据，这些依据需涵盖临床表现、体格检查、既往病史、实验室检查及影像学检查。最后根据分析结果，对所有检出的病原体进行优先级排序。
2. 临床疾病诊断：结合患者责任病原判断的结果，以及临床表现、体格检查、既往病史、实验室检查及影像学检查，判断当前患者所患的疾病。
3. 进一步检查：根据以上的诊断，给出进一步需要检查的项目，并说明理由。若已有信息比较充分，无需进一步检查，则直接给出治疗方案。
4. 治疗方案：依据检查出来的病原体，结合专家共识和相关指南，制定治疗方案，其中包括一般支持治疗、用药方案和指导医患沟通重点。(注意药物不要涉及实际的品牌和剂量，仅做药物大类的推荐)
5. 预后：提示该疾病可能出现的进一步病情变化情况。""",
                    },
                    {"role": "user", "content": prompt},
                ],
                stream=True,
            )
            with st.chat_message("assistant"):
                with st.spinner("生成诊疗建议..."):
                    # 创建一个可更新的容器
                    output_container = st.empty()
                    full_response = ""
                    reasoning_content = ""
                    answer_content = ""
                    is_answering = False
                    for chunk in completion:
                        if not chunk.choices:
                            print("\nUsage:")
                            print(chunk.usage)
                        else:
                            delta = chunk.choices[0].delta
                            if (
                                hasattr(delta, "reasoning_content")
                                and delta.reasoning_content is not None
                            ):
                                full_response += delta.reasoning_content
                                output_container.markdown(full_response)
                                reasoning_content += delta.reasoning_content
                            else:
                                if delta.content != "" and not is_answering:
                                    full_response += "\n\n"
                                    output_container.markdown(full_response)
                                    is_answering = True
                                # 打印回复过程
                                full_response += delta.content
                                output_container.markdown(full_response)
                                answer_content += delta.content

            # 将模型的回答结果和思考过程存入DataFrame
            df.at[index, "模型思考结果"] = reasoning_content
            df.at[index, "模型回答结果"] = answer_content

    recorder_thread.join()
    print("所有消息已处理完成。")
    # 记录耗时
    endTime = datetime.now()
    print(f"消耗：{(endTime - startTime).seconds}s")
    if db is not None:
        cursor.close()
        db.close()
    st.stop()

    st.session_state.patient_phenotype = phenotype_content
    if phenotype_content in phenotype_map:
        st.session_state.current_step = 1
        st.session_state.taskId = phenotype_map[st.session_state.patient_phenotype]
        st.session_state.chat_history[0]["content"] = chat_map[st.session_state.taskId]
        st.rerun()


# 步骤处理函数
def show_step(step_num, content_func):
    if st.session_state.current_step >= step_num:
        content_func()
        if st.session_state.current_step == step_num:
            st.session_state.current_step += 1
            # st.rerun()


# 步骤1：样本信息展示
@st.cache_data(show_spinner=False)
def step1():
    st.header("1. 样本信息")
    col1, col2, col3 = st.columns([2, 1, 2])
    clean_patient_phenotype = clean_map[st.session_state.taskId]

    with open(
        f"data/{st.session_state.taskId}/es_csnv_list.json", encoding="utf-8"
    ) as fp:
        cur_list = json.load(fp)
    csnvIds = [i["csnvId"] for i in cur_list]
    st.session_state.total = len(cur_list)
    st.session_state.csnvIds = csnvIds
    csnv_list = []
    for tmp_csnv in cur_list:
        csnv_list.append(
            {
                "geneSymbol": tmp_csnv["geneSymbol"],
                "transcript": tmp_csnv["transcript"],
                "dnaChange": tmp_csnv["dnaChange"],
                "proteinChange": tmp_csnv["proteinChange"],
            }
        )
    csnv_list = sorted(csnv_list, key=lambda s: s["geneSymbol"])
    st.session_state.csnv_list = csnv_list
    st.session_state.cur_list = cur_list

    with col1:
        # st.metric("临床信息", clean_patient_phenotype)
        st.info("临床信息")
        st.markdown(clean_patient_phenotype)
    with col2:
        st.info("待分析变异数量")
        st.metric("", st.session_state.total)
    with col3:
        st.info("待分析变异：")
        st.dataframe(csnv_list)


# 主流程控制
if st.session_state.current_step > 0:
    show_step(1, step1)
else:
    st.info("读取文件后点击开始处理")
