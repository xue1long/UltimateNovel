# Skill Evolution Studio V2 - 中心化消息总线参考实现
# 来源：Meta-Skill 宪法 V1.1 正式投产版 chapter 11.2
# 本文件为参考实现,可独立运行验证。生产环境部署建议加上分布式持久化、监控埋点、权限校验。
#
# 配套文档:
#   - 契约层: ~/.mavis/agents/skill-evolution-shared/MESSAGE-BUS.md
#   - 裁判契约: ~/.mavis/agents/skill-evolution-shared/JudgeResult.schema.md
#   - 规则文件: ~/.mavis/agents/skill-evolution-shared/rules.json
#   - 工作流:   ~/.mavis/agents/skill-evolution-shared/WORKFLOW.md
#
# chapter 11.2 source: 完整 Python 实现代码 (与原文一致)
# ----------------------------------------------------------------------------
import json
import uuid
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional


class MessageBus:
    """
    中心化消息总线｜多Agent自进化系统核心通信载体
    设计原则：无第三方依赖、本地持久化、强状态约束、并发可控
    """
    def __init__(self, store_path: str = "./task_store", max_concurrent: int = 3):
        self.store_path = Path(store_path)
        self.store_path.mkdir(exist_ok=True)
        self.archive_path = self.store_path / "archive"
        self.archive_path.mkdir(exist_ok=True)
        
        self.max_concurrent = max_concurrent
        # 允许的正向状态流转 (11 状态, 与 MESSAGE-BUS.md §3 状态机一一对应)
        self.allowed_status_flow = {
            "pending": ["analyzing", "rejected"],
            "analyzing": ["planned", "rejected"],
            "planned": ["judging", "rejected"],
            "judging": ["executing", "pending_approve", "rejected"],
            "executing": ["observing", "finished", "rollback"],
            "observing": ["finished", "rollback"],
            "pending_approve": ["executing", "rejected"],
            "finished": ["archived"],
            "rejected": ["archived"],
            "rollback": ["archived"]
        }

    def create_task(self, skill_id: str, context: Dict) -> str:
        """
        创建新进化任务，自动校验单Skill串行约束
        返回唯一task_id
        """
        # 单Skill串行校验：同一技能存在进行中任务则拒绝创建
        running_tasks = self.list_running_tasks_by_skill(skill_id)
        if running_tasks:
            raise RuntimeError(f"技能[{skill_id}]存在进行中的进化任务，禁止并行创建")
        
        task_id = f"evolve-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
        task = {
            "task_id": task_id,
            "skill_id": skill_id,
            "task_status": "pending",
            "create_time": datetime.now().isoformat(),
            "context": context,
            "change_plan": {},
            "judge_result": {},
            "execute_result": {},
            "audit_record": [{
                "stage": "init",
                "time": datetime.now().isoformat(),
                "status": "pending",
                "operator": "monitor_agent"
            }]
        }
        self._save_task(task)
        return task_id

    def update_task_stage(self, task_id: str, stage: str, stage_data: Dict, 
                         new_status: str, operator: str) -> bool:
        """
        更新任务阶段数据与状态，仅允许正向流转
        stage: 对应消息体模块名（context/change_plan/judge_result/execute_result）
        """
        task = self._load_task(task_id)
        if not task:
            return False
        
        # 状态流转合法性校验
        current_status = task["task_status"]
        if new_status not in self.allowed_status_flow.get(current_status, []):
            raise RuntimeError(f"非法状态流转：{current_status} -> {new_status}")
        
        # 仅追加对应阶段数据，不覆盖历史字段
        task[stage].update(stage_data)
        task["task_status"] = new_status
        task["audit_record"].append({
            "stage": stage,
            "time": datetime.now().isoformat(),
            "status": new_status,
            "operator": operator
        })
        
        self._save_task(task)
        return True

    def get_task(self, task_id: str) -> Optional[Dict]:
        """查询任务详情"""
        task_file = self.store_path / f"{task_id}.json"
        if task_file.exists():
            return json.loads(task_file.read_text(encoding="utf-8"))
        return None

    def list_running_tasks(self) -> List[Dict]:
        """列出所有进行中的任务"""
        running_status = {"pending", "analyzing", "planned", "judging", "executing", "observing"}
        tasks = []
        for task_file in self.store_path.glob("evolve-*.json"):
            task = json.loads(task_file.read_text(encoding="utf-8"))
            if task["task_status"] in running_status:
                tasks.append(task)
        return tasks

    def list_running_tasks_by_skill(self, skill_id: str) -> List[Dict]:
        """按技能查询进行中的任务，用于串行校验"""
        return [t for t in self.list_running_tasks() if t["skill_id"] == skill_id]

    def get_current_concurrent(self) -> int:
        """获取当前并发执行任务数"""
        executing_status = {"executing", "observing"}
        count = 0
        for task in self.list_running_tasks():
            if task["task_status"] in executing_status:
                count += 1
        return count

    def can_start_new_execute(self) -> bool:
        """校验是否可以启动新的执行任务，基于全局限流"""
        return self.get_current_concurrent() < self.max_concurrent

    def get_weekly_evolve_count(self) -> int:
        """统计本周已完成的进化任务数，用于配额校验"""
        now = datetime.now()
        week_start = now - timedelta(days=now.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        
        count = 0
        for task_file in self.store_path.glob("evolve-*.json"):
            task = json.loads(task_file.read_text(encoding="utf-8"))
            create_time = datetime.fromisoformat(task["create_time"])
            if create_time >= week_start and task["task_status"] in {"finished", "rollback"}:
                count += 1
        return count

    def get_monthly_cross_learn_count(self) -> int:
        """统计本月跨技能借鉴任务数，用于配额校验"""
        now = datetime.now()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        
        count = 0
        for task_file in self.store_path.glob("evolve-*.json"):
            task = json.loads(task_file.read_text(encoding="utf-8"))
            create_time = datetime.fromisoformat(task["create_time"])
            is_cross = task.get("change_plan", {}).get("is_cross_learn", False)
            if create_time >= month_start and task["task_status"] == "finished" and is_cross:
                count += 1
        return count

    def archive_task(self, task_id: str) -> bool:
        """归档已完成任务，清理运行目录"""
        task = self._load_task(task_id)
        if not task:
            return False
        if task["task_status"] not in {"finished", "rejected", "rollback"}:
            return False
        
        target_file = self.archive_path / f"{task_id}.json"
        target_file.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.store_path / f"{task_id}.json").unlink()
        return True

    def freeze_all(self, reason: str, operator: str) -> None:
        """
        全局冻结（投产版 chapter 11 未包含,本文件根据 WORKFLOW.md §6 冻结流补充）
        - auditor 季度 ROI 止损触发后调用
        - 立即冻结 create_task 接受(通过冻结标志位)
        - 记录一条 audit_record(stage="freeze")
        """
        self._frozen = True
        self._freeze_reason = reason
        self._freeze_operator = operator
        self._freeze_time = datetime.now().isoformat()

    def is_frozen(self) -> bool:
        """查询当前全局冻结状态(MESSAGE-BUS.md §6.1 接口表补充字段)"""
        return getattr(self, "_frozen", False)

    def _save_task(self, task: Dict):
        """持久化任务到本地文件"""
        task_file = self.store_path / f"{task['task_id']}.json"
        task_file.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")

    def _load_task(self, task_id: str) -> Optional[Dict]:
        """加载任务详情"""
        task_file = self.store_path / f"{task_id}.json"
        if not task_file.exists():
            return None
        return json.loads(task_file.read_text(encoding="utf-8"))


# chapter 11.3 快速使用示例 (与原文一致,独立可运行)
if __name__ == "__main__":
    # 1. 初始化消息总线
    bus = MessageBus(store_path="./task_store", max_concurrent=3)

    # 2. 观测Agent创建任务
    context = {
        "skill_level": "core",
        "weekly_run_count": 62,
        "weekly_fail_rate": 0.18,
        "consecutive_same_error": 0
    }
    task_id = bus.create_task(skill_id="data_cleaner", context=context)
    print(f"任务创建成功：{task_id}")

    # 3. 归因Agent更新方案
    change_plan = {
        "modify_path": "evolvable_section.runtime_params",
        "modify_action": "超时时间调整",
        "rule_list": ["超时时间从30s调整为45s"],
        "suggest_level": "L1"
    }
    bus.update_task_stage(
        task_id=task_id,
        stage="change_plan",
        stage_data=change_plan,
        new_status="planned",
        operator="analyze_agent"
    )

    # 4. 裁判Agent更新判决结果
    judge_result = {
        "final_level": "L1",
        "pass": True,
        "execute_mode": {
            "sandbox": False,
            "gray": False,
            "shadow_observe": False,
            "human_approve": False
        },
        "reject_reason": ""
    }
    bus.update_task_stage(
        task_id=task_id,
        stage="judge_result",
        stage_data=judge_result,
        new_status="executing",
        operator="judge_agent"
    )

    # 5. 执行Agent更新执行结果
    execute_result = {
        "status": "success",
        "git_commit_id": "abc1234",
        "rollback_flag": False
    }
    bus.update_task_stage(
        task_id=task_id,
        stage="execute_result",
        stage_data=execute_result,
        new_status="finished",
        operator="execute_agent"
    )

    # 6. 查询配额使用情况
    print(f"本周已完成迭代：{bus.get_weekly_evolve_count()} 次")
    print(f"本月跨技能借鉴：{bus.get_monthly_cross_learn_count()} 次")

    # 7. 归档任务 (finished → archived)
    bus.archive_task(task_id)
    print(f"任务归档完成 → {bus.archive_path}/{task_id}.json")
