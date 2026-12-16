"""Discover trusted tool modules and bind their handlers per harness session."""

import inspect
import json
import pkgutil
from functools import partial
from importlib import import_module

from pydantic import BaseModel, ConfigDict


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def tool(schema: type[Arguments], *, action: bool = False):
    """Expose an async function using its name, docstring and argument model."""

    def decorate(handler):
        if not inspect.iscoroutinefunction(handler) or not inspect.getdoc(handler):
            raise TypeError(f"{handler.__name__} must be async and have a docstring")
        if not issubclass(schema, Arguments):
            raise TypeError(f"{handler.__name__} requires an Arguments subclass")
        handler.__game_tool__ = (schema, action)
        return handler

    return decorate


class Tools:
    def __init__(self, execute=None):
        self.execute = execute
        self.registry = {}
        self.seen = set()
        self.action_names = set()
        self._discover(__path__, __name__)

    def _discover(self, paths, package):
        for info in sorted(pkgutil.iter_modules(paths), key=lambda item: item.name):
            if info.name.startswith("_") or info.ispkg:
                continue
            module = import_module(f"{package}.{info.name}")
            for name, fn in inspect.getmembers(module, inspect.isfunction):
                spec = getattr(fn, "__game_tool__", None)
                if (
                    spec is None
                    or fn.__module__ != module.__name__
                    or name != fn.__name__
                ):
                    continue
                schema, action = spec
                handler = partial(fn, execute=self.execute) if action else fn
                inspect.signature(handler).bind(object())
                self.register(name, inspect.getdoc(fn), schema, handler)
                if action:
                    self.action_names.add(name)

    def register(self, name, description, schema, handler):
        if name in self.registry:
            raise ValueError(f"Duplicate tool name: {name}")
        self.registry[name] = description, schema, handler

    def declarations(self):
        return [
            {
                "name": name,
                "description": desc,
                "parameters": schema.model_json_schema(),
            }
            for name, (desc, schema, _) in self.registry.items()
        ]

    async def dispatch(self, call, fresh):
        try:
            if not call["id"]:
                raise ValueError("Missing tool call ID")
            else:
                if call["id"] in self.seen:
                    raise ValueError("Duplicate call")
                self.seen.add(call["id"])
            _, schema, handler = self.registry[call["name"]]
            data = schema.model_validate_json(call["arguments"])
            if not fresh():
                raise ValueError("Observation expired")
            result = await handler(data)
        except (KeyError, ValueError, TypeError, RuntimeError, OSError) as exc:
            result = {"error": str(exc)[:300] or type(exc).__name__}
        print(
            json.dumps(
                {"tool": call["name"], "args": call["arguments"], "result": result}
            ),
            flush=True,
        )
        return json.dumps(result)
