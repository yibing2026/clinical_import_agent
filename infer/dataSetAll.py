import pymysql
from tqdm import tqdm
import json
import random


def mysql():
    # 连接到MySQL数据库的函数
    db = pymysql.connect(
        host="10.49.55.8",
        port=8084,
        user="root",
        password="Hello,123",
        database="ganran",
    )
    # cursor = db.cursor()
    return db


def string(s):
    if s == None:
        return ""
    else:
        return str(s)


dingzhiMap = {
    "腹水": "FC_ascites",
    "脓液": "FC_ascites",
    "组织": "FC_ascites",
    "关节液": "FC_ascites",
    "引流液": "FC_ascites",
    "尿液": "FC_ascites",
    "小肠液": "FC_ascites",
    "bloodD": "blood_dna",
    "血浆": "blood_dna",
    "bloodR": "blood_rna",
    "FC_bloodR": "blood_rna",
    "脑脊液": "csf_dna",
    "FC_csfD": "csf_dna",
    "csfR": "csf_rna",
    "FC_csfR": "csf_rna",
    "胸水": "FC_hydrothorax",
    "器官灌洗液": "FC_hydrothorax",
    "胆汁": "FC_hydrothorax",
    "心包积液": "FC_hydrothorax",
    "眼内液": "FC_hydrothorax",
    "肺泡灌洗液": "balf",
    "痰液": "balf",
    "咽拭子": "balf",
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
db = mysql()
cursor = db.cursor(pymysql.cursors.DictCursor)
# 选出数据集
cursor.execute(
    "SELECT SampleID, type, sex, Age, 临床表现, 临床诊断, dataSet, linchuang, mianyi FROM sample_renji_bak WHERE dataSet = 1 AND `Flag` = 1 AND `linchuang` = 1 AND `mianyi` IN (1,2)"
)
result = cursor.fetchall()
print(f"task len: {len(result)}")
res = []
res_count = {"阳": 0, "阴": 0}
# 使用tqdm的上下文管理器
with tqdm(result, desc="Processing dataSet", unit="task") as pbar:
    for task in pbar:
        uuid = task["SampleID"]
        Stype = task["type"]
        mianyi = task["mianyi"]
        pathogen_list = []
        tmp_count = 0
        # 处理pathogen，取报出
        cursor.execute(
            f"SELECT pathogen.UUID, pathogen.type, pathogen.Flag, pathogen.Label, pathogen.Latin, pathogen.Chinese, pathogen.CovRate, pathogen.GenusLatin, pathogen.GenusChi, pathogen.SDLatin_smrn, pathogen.SDLatin_smrn_Rank, pathogen.SDG_SMRN, pathogen.SDG_SMRN_Rank, pathogen.Latin_Re_Abu, pathogen.Genus_Re_Abu, pathogen.Depth_Ratio, pathogen.Shannon_index, pathogen.Gram, pathogen.LatinID, anno.Description FROM pathogen_renji_bak AS pathogen LEFT JOIN anno ON pathogen.LatinID = anno.NameID WHERE pathogen.UUID = '{uuid}'"
        )
        pathogen_list.extend(cursor.fetchall())
        # 处理信息
        for i in pathogen_list:
            # 定植菌列表
            i["dingzhi"] = "不确定"
            dingzhiType = dingzhiMap.get(string(Stype))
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
            # 补充患者信息
            clinical = "是"
            if not task["临床表现"] and not task["临床诊断"]:
                clinical = "否"
            i["StypeChinese"] = Stype
            i["Gender"] = task["sex"]
            i["Age"] = task["Age"]
            i["临床表现"] = task["临床表现"]
            i["临床诊断"] = task["临床诊断"]
            i["Stype"] = Stype
            i["是否有表型"] = clinical
            i["mianyi"] = mianyi
            res.append(i)
            if i["Label"] == 0:
                res_count["阴"] += 1
            else:
                res_count["阳"] += 1
# 关闭连接
cursor.close()
db.close()
dataSet = []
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
mianyi_dic = {
    "": "",
    1: "正常",
    2: "抑制",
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
        "年龄": string(i["Age"]),
        "性别": string(i["Gender"]),
        "临床表型": string(i["临床表现"]),
        "医生诊断": string(i["临床诊断"]),
    }
    gram = gram_dic.get(i.get("Gram", ""), "")
    dataSet.append(
        {
            "messages": [
                {
                    "role": "system",
                    "content": """请你扮演一个资深的临床感染病学专家，通过以下数据交叉验证确定责任病原体：1.患者的临床表型，包括患者的基础疾病、免疫状态以及近期用药情况等；2.宏基因组测序（Metagenomics Next Generation Sequencing, mNGS）数据，综合考虑检出病原的检出序列数、丰度、覆盖率以及阴性样本的mNGS数据（阴性样本的mNGS数据中检测出来的病原往往是由于环境、实验耗材等因素带来的微生物背景污染），判断该病原对于患者是有害、无害还是由于污染带来的背景菌。""",
                },
                {
                    "role": "user",
                    "content": f'病原基本信息：{pathogen_info}。分析过程中需要注意，至少要结合如下三个要素：检出病原可信度、是否背景病原、与临床表型的关联性。我将给你说明怎样对这三个要素进行具体判断。',
                },
                {
                    "role": "assistant",
                    "content": "好的，我会按照三个要素进行分析。",
                },
                {
                    "role": "user",
                    "content": f'要素一、判断病原可信度：\n你可以依次参考以下六个方面来综合判断病原的可信度。\n\t1.种-检出序列数：{string(i["SDLatin_smrn"])}。数值越大则代表该病原在患者的样本中浓度越高，该病原真实存在的可信度越高，病原所属的属-检出序列数为{string(i["SDG_SMRN"])}。\n\t2.覆盖率：{string(i["CovRate"])}。代表该病原的全部基因有多大的比例被检测到，数值越接近1，代表该病原真实存在的可信度越高。\n\t3.检出个数均衡程度：{string(i["Depth_Ratio"])}。代表该病原的理论覆盖深度与实际深度的比值，数值越接近1，则可信度越高。\n\t4.检出分布均衡程度：{string(i["Shannon_index"])}。代表检出的序列在该病原全基因组上的分布情况，数值越接近1，则可信度越高。\n\t5.种-丰度：{string(i["Latin_Re_Abu"])}。代表当前样本检测出的序列中，该病原在全部同属病原中所占的比例，数值越接近100，代表该病原越重要，所属的属-丰度为{string(i["Genus_Re_Abu"])}。\n\t6.该病原所在的属的排序为：{string(i["SDG_SMRN_Rank"])}，所在的种的排序为：{string(i["SDLatin_smrn_Rank"])}，排序越高越可信。\n要素二、判断背景病原：\n\t1.人体的不同组织中可能本就存在定植菌，有些定植菌在特定情况下会从无害变为有害，患者的mNGS检测组织为：{string(i["StypeChinese"])}，该病原“{string(i["dingzhi"])}”此类组织的常见定植菌。\n\n根据以上信息可以进行初步判断病原是否有害，请回答：有害、无害或背景。',
                },
                {
                    "role": "assistant",
                    "content": f'初步判断为：{flag_dic[i["Flag"]]}。',
                },
                {
                    "role": "user",
                    "content": f'要素三、判断致病性：\n\t患者信息为：{patient_info}。\n\t患者的免疫状态为：{mianyi_dic.get(i["mianyi"], "")}，这一点对判断至关重要。\n\t病原的致病信息为：{string(i["Description"])}。\n请根据以上信息，判断该病原对患者是否有害，请回答：有害或无害。',
                },
                {
                    "role": "assistant",
                    "content": flag_dic[i["Label"]],
                },
            ],
            "UUID": i["UUID"],
            "Latin": i["Latin"],
            "Chinese": i["Chinese"],
            "Flag": flag_dic[i["Flag"]],
            "Label": flag_dic[i["Label"]],
            "属排名": i["SDG_SMRN_Rank"],
            "种排名": i["SDLatin_smrn_Rank"],
            "病原类型": i["type"],
            "取样部位": Stype,
            "是否定植": i["dingzhi"],
            "是否有表型": i["是否有表型"],
            "mianyi": i["mianyi"],
        }
    )


def knuth_shuffle(arr):
    n = len(arr)
    for i in range(n - 1, 0, -1):
        j = random.randint(0, i)
        arr[i], arr[j] = arr[j], arr[i]


knuth_shuffle(dataSet)

with open("renjiTrainLinchuangMianyi.jsonl", "w", encoding="utf-8") as fp:
    for i in dataSet:
        fp.write(json.dumps(i, ensure_ascii=False) + "\n")
print(f"sample count: {len(result)}")
print(f"len dataSet: {len(res)}")
print(f"res_count: {res_count}")
