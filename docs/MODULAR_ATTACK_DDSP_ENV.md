# Modular-Attack DDSP Environment

这份文档只说明一件事：把当前项目的 `modular-attack` conda 环境升级成既能跑本项目，也能直接跑本机 `/home/zhuzy/projects/DDSP` 核心入口的统一环境。

## 结论

当前 `modular-attack` 环境原来过轻，只有：

- `python=3.11`
- `numpy`

这不足以 import DDSP 的关键模块。实际对比 `/home/zhuzy/projects/DDSP` 后，最直接的缺口是：

- `torch`
- `numba`
- `tqdm`
- `scikit-learn`
- `matplotlib`

此外，为了避免和 `numba` / `DDSP` 侧的老依赖组合冲突，`numpy` 需要从 `>=2` 收回到 `1.x` 兼容带。

## 当前环境定义

`environment.yml` 现在把 `modular-attack` 固定到：

- `python=3.11`
- `numpy>=1.24,<1.27`
- `scipy>=1.10,<1.11`
- `scikit-learn>=1.3,<1.4`
- `numba>=0.58,<0.59`
- `matplotlib>=3.7,<3.8`
- `tqdm>=4.67,<5`
- `pytorch>=2.4,<2.5`

## 为什么这样配

- `python=3.11`
  - 保持当前项目对现代类型语法的支持。
- `numpy<1.27`
  - `DDSP` 侧会经过 `numba`，不能继续放任 `numpy 2.x`。
- `pytorch`
  - DDSP 的 `SELFRec.py`、`SASRec.py`、`SASRec_CleaR_BlackBox_Diversity_3.py` 都直接 import `torch`。
- `scikit-learn` + `matplotlib`
  - `DDSP/model/sequential/SASRec.py` 直接依赖 `TSNE` 和 `matplotlib.pyplot`。
- `numba`
  - `DDSP/util/algorithm.py` 直接依赖。
- `tqdm`
  - DDSP 的 attack path 直接依赖。

## 更新命令

新建环境：

```bash
conda env create -f environment.yml
conda activate modular-attack
```

更新已有环境：

```bash
conda env update -n modular-attack -f environment.yml --prune
conda activate modular-attack
```

## 验证命令

环境更新后，执行：

```bash
python experiments/check_ddsp_environment.py --ddsp-root /home/zhuzy/projects/DDSP --json
```

通过条件：

- 关键包都能 import
- `SELFRec`
- `util.attack_tool`
- `model.sequential.SASRec`
- `model.attack.SASRec_CleaR_BlackBox_Diversity_3`
- `conf/ddsp_beauty.conf` 可以被 `ModelConf` 解析

## 当前机器上的实际状态

我本轮检查到：

- `/home/zhuzy/miniconda3/envs/modular-attack/bin/python`
  - `Python 3.11.15`
  - 当前还没有 `torch`
- `/home/zhuzy/miniconda3/envs/ddsp/bin/python`
  - `Python 3.8.20`
  - 已有 `torch 2.4.1+cu121`

所以本轮修改的意义是：

- 不再依赖那个单独的 `ddsp` 环境才能跑 DDSP
- 让 `modular-attack` 成为统一的 Python 3.11 运行环境
- 避免为了 DDSP 去把当前仓库大范围降级回 Python 3.8
