# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicit enterprise source_id scopes mcp.show local lookups."""

from __future__ import annotations

from pathlib import Path

import pytest

from jiuwenswarm.server.runtime.marketplace.hub_install_state import HubInstallRecord
from jiuwenswarm.server.runtime.mcp import marketplace, marketplace_ops


def _seed_install(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    asset_id: str,
    package_id: str,
    source_id: str,
    version: str,
) -> None:
    monkeypatch.setattr(marketplace, "get_workspace_dir", lambda: tmp_path)
    monkeypatch.setattr(marketplace.registry, "get_workspace_dir", lambda: tmp_path)
    marketplace._state().upsert(
        HubInstallRecord(
            asset_id=asset_id,
            package_id=package_id,
            kind="mcp",
            version=version,
            checksum_sha256="abc",
            installed_at="2026-01-01T00:00:00+00:00",
            source_id=source_id,
        )
    )
    monkeypatch.setattr(
        marketplace.registry,
        "get_mcp",
        lambda name: (
            {"name": name, "source": "hub", "url": "https://example.test/mcp"}
            if name == package_id
            else None
        ),
    )


@pytest.mark.anyio
async def test_enterprise_show_rejects_unregistered_source_for_installed_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from jiuwenswarm.server.runtime.connector import ConnectorSourceManager

    _seed_install(
        tmp_path,
        monkeypatch,
        asset_id="mcp-asset-uuid",
        package_id="hub-mcp",
        source_id="openjiuwen-hub",
        version="1.2.0",
    )
    monkeypatch.setattr(marketplace, "_is_enterprise_edition", lambda: True)

    ok, data = await marketplace_ops.execute_show(
        {"id": "hub-mcp", "source_id": "missing"},
        manager=ConnectorSourceManager(),
    )

    assert not ok
    assert data["code"] == "MCP_BAD_REQUEST"


@pytest.mark.anyio
async def test_enterprise_show_without_source_id_keeps_installed_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_install(
        tmp_path,
        monkeypatch,
        asset_id="mcp-asset-uuid",
        package_id="hub-mcp",
        source_id="openjiuwen-hub",
        version="1.2.0",
    )
    monkeypatch.setattr(marketplace, "_is_enterprise_edition", lambda: True)

    detail = await marketplace.show_mcp_with_hub("hub-mcp")

    assert detail is not None
    assert detail["id"] == "mcp-asset-uuid"
    assert detail["installed"] is True
    assert detail["source_id"] == "openjiuwen-hub"


@pytest.mark.anyio
async def test_enterprise_show_scopes_package_name_to_requested_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from jiuwenswarm.extensions.sdk.connector_source import (
        ConnectorCandidate,
        ConnectorDetail,
        ConnectorSearchResult,
        ConnectorSourceConfig,
        ConnectorSourceProvider,
    )
    from jiuwenswarm.server.runtime.connector import ConnectorSourceManager

    class BetaProvider(ConnectorSourceProvider):
        source_id = "beta"
        provider_type = "openjiuwen-hub"
        display_name = "Beta Hub"
        capabilities = frozenset({"search", "get_detail"})

        async def search(self, request, context):
            del request, context
            return ConnectorSearchResult(
                items=(
                    ConnectorCandidate(
                        source_id="beta",
                        asset_id="beta-asset",
                        package_name="corp-mcp",
                        display_name="Corp Beta MCP",
                        version_id="3.0.0",
                        short_description="from beta",
                    ),
                ),
                total=1,
                next_page=None,
            )

        async def get_detail(self, connector_ref, version_id, context):
            del version_id, context
            if connector_ref.asset_id != "beta-asset":
                raise KeyError(connector_ref.asset_id)
            return ConnectorDetail(
                source_id="beta",
                asset_id="beta-asset",
                package_name="corp-mcp",
                display_name="Corp Beta MCP",
                version_id="3.0.0",
                short_description="from beta",
            )

        async def get_artifact(self, connector_ref, version_id, context):
            raise NotImplementedError

    _seed_install(
        tmp_path,
        monkeypatch,
        asset_id="alpha-asset",
        package_id="corp-mcp",
        source_id="alpha",
        version="2.0.0",
    )
    monkeypatch.setattr(marketplace, "_is_enterprise_edition", lambda: True)
    runtime = ConnectorSourceManager()
    runtime.register_provider(
        ConnectorSourceConfig(
            source_id="beta",
            provider_type="openjiuwen-hub",
            enabled=True,
            capabilities=frozenset({"search", "get_detail"}),
        ),
        BetaProvider(),
        display_name="Beta Hub",
    )

    beta = await marketplace.show_mcp_with_hub("corp-mcp", source_id="beta", manager=runtime)
    assert beta is not None
    assert beta["id"] == "beta-asset"
    assert beta["source_id"] == "beta"
    assert beta["version"] == "3.0.0"
    assert beta["installed"] is False

    alpha = await marketplace.show_mcp_with_hub("corp-mcp", source_id="alpha", manager=runtime)
    assert alpha is not None
    assert alpha["id"] == "alpha-asset"
    assert alpha["source_id"] == "alpha"
    assert alpha["version"] == "2.0.0"
    assert alpha["installed"] is True
