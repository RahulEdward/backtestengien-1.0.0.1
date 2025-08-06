#!/usr/bin/env python3
"""
Setup script for backtest-genie
"""

from setuptools import setup, find_packages
import os

# Read the README file
with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

# Read requirements
with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

# Version
VERSION = "1.0.0"

setup(
    name="backtest-genie",
    version=VERSION,
    author="BacktestGenie Team",
    author_email="contact@backtestgenie.com",
    description="Professional-grade backtesting and algorithmic trading platform for Indian markets",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/backtestgenie/backtest-genie",
    project_urls={
        "Bug Tracker": "https://github.com/backtestgenie/backtest-genie/issues",
        "Documentation": "https://docs.backtestgenie.com",
        "Source Code": "https://github.com/backtestgenie/backtest-genie",
    },
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Financial and Insurance Industry",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Topic :: Office/Business :: Financial :: Investment",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
        "Topic :: Software Development :: Libraries :: Python Modules",
    ],
    python_requires=">=3.8",
    install_requires=requirements,
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-asyncio>=0.21.0",
            "pytest-cov>=3.0.0",
            "black>=22.0.0",
            "flake8>=5.0.0",
            "mypy>=0.971",
        ],
        "docs": [
            "sphinx>=5.0.0",
            "sphinx-rtd-theme>=1.0.0",
        ],
        "ml": [
            "torch>=1.12.0",
            "tensorflow>=2.9.0",
            "scikit-learn>=1.1.0",
        ],
        "brokers": [
            "kiteconnect>=4.0.0",
        ],
        "all": [
            "pytest>=7.0.0",
            "pytest-asyncio>=0.21.0",
            "pytest-cov>=3.0.0",
            "black>=22.0.0",
            "flake8>=5.0.0",
            "mypy>=0.971",
            "sphinx>=5.0.0",
            "sphinx-rtd-theme>=1.0.0",
            "torch>=1.12.0",
            "tensorflow>=2.9.0",
            "scikit-learn>=1.1.0",
            "kiteconnect>=4.0.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "backtest-genie=backtest_genie.cli:main",
        ],
    },
    include_package_data=True,
    package_data={
        "backtest_genie": [
            "data/*.csv",
            "data/*.json",
            "templates/*.html",
            "static/*",
        ],
    },
    keywords=[
        "backtesting",
        "algorithmic trading",
        "quantitative finance",
        "indian stock market",
        "nse",
        "bse",
        "zerodha",
        "upstox",
        "machine learning",
        "reinforcement learning",
        "risk management",
        "portfolio optimization",
        "trading strategies",
        "financial analysis",
    ],
    zip_safe=False,
)