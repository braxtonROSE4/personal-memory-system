#!/usr/bin/env python3
"""
Integration tests for memory server build

Tests npm install + TypeScript compilation + indexer
"""
import pytest
import subprocess
import shutil
from pathlib import Path


@pytest.fixture
def memory_server_dir():
    return Path("/Users/user/Desktop/personal-memory-system/core/memory-server")


class TestMemoryServerBuild:
    """Test memory server build pipeline"""

    def test_npm_install(self, memory_server_dir, tmp_path):
        """I22: npm install succeeds"""
        # Copy memory-server to temp dir
        server_copy = tmp_path / "memory-server"
        shutil.copytree(memory_server_dir, server_copy)

        result = subprocess.run(
            ["npm", "install"],
            cwd=str(server_copy),
            capture_output=True,
            text=True,
            timeout=120
        )

        assert result.returncode == 0, f"npm install failed: {result.stderr}"
        assert (server_copy / "node_modules").exists()

    def test_typescript_build(self, memory_server_dir, tmp_path):
        """I23: TypeScript compilation succeeds"""
        server_copy = tmp_path / "memory-server"
        shutil.copytree(memory_server_dir, server_copy)

        # Install first
        subprocess.run(
            ["npm", "install"],
            cwd=str(server_copy),
            capture_output=True,
            timeout=120
        )

        # Build
        result = subprocess.run(
            ["npm", "run", "build"],
            cwd=str(server_copy),
            capture_output=True,
            text=True,
            timeout=60
        )

        assert result.returncode == 0, f"Build failed: {result.stderr}"
        assert (server_copy / "dist").exists()
        assert (server_copy / "dist" / "index.js").exists()

    def test_dist_contains_all_files(self, memory_server_dir, tmp_path):
        """I24: All expected JS files in dist/"""
        server_copy = tmp_path / "memory-server"
        shutil.copytree(memory_server_dir, server_copy)

        subprocess.run(["npm", "install"], cwd=str(server_copy), capture_output=True, timeout=120)
        subprocess.run(["npm", "run", "build"], cwd=str(server_copy), capture_output=True, timeout=60)

        dist = server_copy / "dist"
        expected_files = ["index.js", "indexer.js", "search.js", "embeddings.js"]
        for f in expected_files:
            assert (dist / f).exists(), f"Missing: dist/{f}"

    def test_vitest_runs(self, memory_server_dir, tmp_path):
        """I25: Vitest tests run successfully"""
        server_copy = tmp_path / "memory-server"
        shutil.copytree(memory_server_dir, server_copy)

        subprocess.run(["npm", "install"], cwd=str(server_copy), capture_output=True, timeout=120)

        result = subprocess.run(
            ["npm", "test"],
            cwd=str(server_copy),
            capture_output=True,
            text=True,
            timeout=60
        )

        assert result.returncode == 0, f"Tests failed: {result.stderr}\n{result.stdout}"

    def test_package_json_valid(self, memory_server_dir):
        """I26: package.json is valid and has correct scripts"""
        import json
        pkg = json.loads((memory_server_dir / "package.json").read_text())

        assert pkg["name"] == "memory-search"
        assert "build" in pkg["scripts"]
        assert "test" in pkg["scripts"]
        assert "index" in pkg["scripts"]
        assert "better-sqlite3" in pkg["dependencies"]
        assert "@modelcontextprotocol/sdk" in pkg["dependencies"]

    def test_tsconfig_valid(self, memory_server_dir):
        """I27: tsconfig.json is valid JSON"""
        import json
        config = json.loads((memory_server_dir / "tsconfig.json").read_text())
        assert "compilerOptions" in config
