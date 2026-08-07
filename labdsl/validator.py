from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable


class ValidationError(ValueError):
    pass


REQUIRED_TOP_LEVEL_KEYS = {"version", "meta", "devices", "scenes", "actions", "procedures"}
ALLOWED_DEVICE_KINDS = {"sensor", "actuator", "controller", "storage", "composite", "custom"}
ALLOWED_STEP_TYPES = {"action", "procedure", "parallel", "conditional", "loop", "wait", "annotate"}


def load_experiment(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    validate_experiment(data)
    return data


def save_experiment(data: dict[str, Any], path: str | Path) -> None:
    validate_experiment(data)
    with Path(path).open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def validate_experiment(data: Any) -> None:
    if not isinstance(data, dict):
        raise ValidationError("顶层必须是 JSON 对象")

    missing = REQUIRED_TOP_LEVEL_KEYS - data.keys()
    if missing:
        raise ValidationError(f"缺少顶层字段: {', '.join(sorted(missing))}")

    _require_type(data["version"], str, "version")
    _require_dict(data["meta"], "meta")
    _require_list(data["devices"], "devices")
    _require_list(data["scenes"], "scenes")
    _require_list(data["actions"], "actions")
    _require_list(data["procedures"], "procedures")

    devices = _index_by_id(data["devices"], "devices")
    scenes = _index_by_id(data["scenes"], "scenes")
    actions = _index_by_id(data["actions"], "actions")
    procedures = _index_by_id(data["procedures"], "procedures")

    for device in data["devices"]:
        _validate_device(device)

    for device in data["devices"]:
        if device.get("kind") == "composite":
            for member in device.get("members", []):
                _require_ref(member, devices, "devices.members")

    for scene in data["scenes"]:
        _validate_scene(scene, devices)

    for action in data["actions"]:
        _validate_action(action, devices)

    for procedure in data["procedures"]:
        _validate_procedure(procedure, scenes, actions, procedures)


def _validate_device(device: Any) -> None:
    _require_dict(device, "device")
    _require_id_name(device, "device")
    kind = device.get("kind")
    if kind is not None:
        _require_type(kind, str, "device.kind")
        if kind not in ALLOWED_DEVICE_KINDS:
            raise ValidationError(f"device.kind 不合法: {kind}")

    if "attributes" in device:
        _require_dict(device["attributes"], f"device[{device['id']}].attributes")
    if "states" in device:
        _require_list(device["states"], f"device[{device['id']}].states")
        _index_by_id(device["states"], f"device[{device['id']}].states")
    if "configs" in device:
        _require_list(device["configs"], f"device[{device['id']}].configs")
        _index_by_id(device["configs"], f"device[{device['id']}].configs")


def _validate_scene(scene: Any, devices: dict[str, Any]) -> None:
    _require_dict(scene, "scene")
    _require_id_name(scene, "scene")
    _require_list(scene.get("devices", []), f"scene[{scene['id']}].devices")
    for binding in scene.get("devices", []):
        _require_dict(binding, f"scene[{scene['id']}].devices.item")
        device_id = binding.get("device")
        if not isinstance(device_id, str) or device_id not in devices:
            raise ValidationError(f"scene[{scene['id']}].devices 引用了未知设备: {device_id}")
        device = devices[device_id]
        if "config" in binding:
            config_id = binding["config"]
            config_ids = {config.get("id") for config in device.get("configs", []) if isinstance(config, dict)}
            if config_id not in config_ids:
                raise ValidationError(
                    f"scene[{scene['id']}].devices 中设备 {device_id} 的配置不存在: {config_id}"
                )
        if "state" in binding:
            state_id = binding["state"]
            state_ids = {state.get("id") for state in device.get("states", []) if isinstance(state, dict)}
            if state_id not in state_ids:
                raise ValidationError(
                    f"scene[{scene['id']}].devices 中设备 {device_id} 的状态不存在: {state_id}"
                )
    if "layout" in scene:
        _require_dict(scene["layout"], f"scene[{scene['id']}].layout")


def _validate_action(action: Any, devices: dict[str, Any]) -> None:
    _require_dict(action, "action")
    _require_id_name(action, "action")
    depends_on = action.get("dependsOn", [])
    _require_list(depends_on, f"action[{action['id']}].dependsOn")
    for device_id in depends_on:
        _require_ref(device_id, devices, f"action[{action['id']}].dependsOn")

    operations = action.get("operations", [])
    _require_list(operations, f"action[{action['id']}].operations")
    for operation in operations:
        _require_dict(operation, f"action[{action['id']}].operations.item")
        target = operation.get("target")
        _require_ref(target, devices, f"action[{action['id']}].operations.target")
        command = operation.get("command")
        _require_type(command, str, f"action[{action['id']}].operations.command")
        if "args" in operation:
            _require_dict(operation["args"], f"action[{action['id']}].operations.args")
        if "setState" in operation:
            _require_type(operation["setState"], str, f"action[{action['id']}].operations.setState")


def _validate_procedure(
    procedure: Any,
    scenes: dict[str, Any],
    actions: dict[str, Any],
    procedures: dict[str, Any],
) -> None:
    _require_dict(procedure, "procedure")
    _require_id_name(procedure, "procedure")
    scene_id = procedure.get("scene")
    _require_type(scene_id, str, f"procedure[{procedure['id']}].scene")
    if scene_id not in scenes:
        raise ValidationError(f"procedure[{procedure['id']}].scene 引用了未知场景: {scene_id}")

    steps = procedure.get("steps", [])
    _require_list(steps, f"procedure[{procedure['id']}].steps")
    for step in steps:
        _validate_step(step, actions, procedures, f"procedure[{procedure['id']}].steps")


def _validate_step(step: Any, actions: dict[str, Any], procedures: dict[str, Any], path: str) -> None:
    _require_dict(step, path)
    step_type = step.get("type")
    _require_type(step_type, str, f"{path}.type")
    if step_type not in ALLOWED_STEP_TYPES:
        raise ValidationError(f"{path}.type 不合法: {step_type}")

    if step_type == "action":
        _require_ref(step.get("ref"), actions, f"{path}.ref")
    elif step_type == "procedure":
        _require_ref(step.get("ref"), procedures, f"{path}.ref")
    elif step_type == "parallel":
        branches = step.get("branches", [])
        _require_list(branches, f"{path}.branches")
        for branch in branches:
            _require_list(branch, f"{path}.branches.item")
            for child in branch:
                _validate_step(child, actions, procedures, f"{path}.branches.item")
    elif step_type == "conditional":
        branches = step.get("branches", [])
        _require_list(branches, f"{path}.branches")
        for branch in branches:
            _require_dict(branch, f"{path}.branches.item")
            _require_type(branch.get("when"), str, f"{path}.branches.item.when")
            _require_list(branch.get("steps", []), f"{path}.branches.item.steps")
            for child in branch.get("steps", []):
                _validate_step(child, actions, procedures, f"{path}.branches.item.steps")
    elif step_type == "loop":
        if "count" in step:
            _require_type(step["count"], int, f"{path}.count")
            if step["count"] < 0:
                raise ValidationError(f"{path}.count 不能为负数")
        if "until" in step:
            _require_type(step["until"], str, f"{path}.until")
        body = step.get("body", [])
        _require_list(body, f"{path}.body")
        for child in body:
            _validate_step(child, actions, procedures, f"{path}.body")
    elif step_type == "wait":
        if "seconds" in step:
            if not isinstance(step["seconds"], (int, float)):
                raise ValidationError(f"{path}.seconds 必须是数字")
            if step["seconds"] < 0:
                raise ValidationError(f"{path}.seconds 不能为负数")
    elif step_type == "annotate":
        _require_type(step.get("text"), str, f"{path}.text")


def _require_dict(value: Any, path: str) -> None:
    if not isinstance(value, dict):
        raise ValidationError(f"{path} 必须是对象")


def _require_list(value: Any, path: str) -> None:
    if not isinstance(value, list):
        raise ValidationError(f"{path} 必须是数组")


def _require_type(value: Any, expected_type: type | tuple[type, ...], path: str) -> None:
    if not isinstance(value, expected_type):
        raise ValidationError(f"{path} 类型错误")


def _require_id_name(value: dict[str, Any], path: str) -> None:
    _require_type(value.get("id"), str, f"{path}.id")
    if not value.get("id"):
        raise ValidationError(f"{path}.id 不能为空")
    _require_type(value.get("name"), str, f"{path}.name")
    if not value.get("name"):
        raise ValidationError(f"{path}.name 不能为空")


def _index_by_id(items: Iterable[Any], path: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for item in items:
        _require_dict(item, path)
        item_id = item.get("id")
        _require_type(item_id, str, f"{path}.id")
        if not item_id:
            raise ValidationError(f"{path}.id 不能为空")
        if item_id in result:
            raise ValidationError(f"{path} 中存在重复 id: {item_id}")
        result[item_id] = item
    return result


def _require_ref(ref: Any, index: dict[str, Any], path: str) -> None:
    _require_type(ref, str, path)
    if ref not in index:
        raise ValidationError(f"{path} 引用了未知对象: {ref}")
