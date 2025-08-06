# backtest_genie/cli.py

"""
Command Line Interface for BacktestGenie

Provides easy-to-use commands for common operations like running backtests,
managing brokers, and accessing examples.
"""

import argparse
import sys
import os
import asyncio
from pathlib import Path
import logging

from . import __version__, get_info


def setup_logging(verbose: bool = False):
    """Setup logging configuration"""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )


def cmd_version(args):
    """Show version information"""
    info = get_info()
    print(f"BacktestGenie v{info['version']}")
    print(f"Description: {info['description']}")
    print(f"Author: {info['author']}")
    print(f"License: {info['license']}")
    print(f"URL: {info['url']}")


def cmd_examples(args):
    """List and run examples"""
    examples_dir = Path(__file__).parent.parent / "examples"
    
    if not examples_dir.exists():
        print("Examples directory not found!")
        return
    
    examples = list(examples_dir.glob("*.py"))
    
    if args.list:
        print("Available examples:")
        for i, example in enumerate(examples, 1):
            print(f"  {i}. {example.stem}")
        return
    
    if args.run:
        example_name = args.run
        if not example_name.endswith('.py'):
            example_name += '.py'
        
        example_path = examples_dir / example_name
        if not example_path.exists():
            print(f"Example '{example_name}' not found!")
            print("Use 'backtest-genie examples --list' to see available examples")
            return
        
        print(f"Running example: {example_name}")
        os.system(f"python {example_path}")


def cmd_init(args):
    """Initialize a new BacktestGenie project"""
    project_name = args.name
    project_dir = Path(project_name)
    
    if project_dir.exists():
        print(f"Directory '{project_name}' already exists!")
        return
    
    # Create project structure
    project_dir.mkdir()
    (project_dir / "strategies").mkdir()
    (project_dir / "data").mkdir()
    (project_dir / "results").mkdir()
    (project_dir / "config").mkdir()
    
    # Create main.py
    main_py = """#!/usr/bin/env python3
\"\"\"
Main script for {project_name} BacktestGenie project
\"\"\"

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from backtest_genie import BacktestEngine, Strategy
from backtest_genie.brokers import PaperTradingBroker, BrokerConfig


class MyStrategy(Strategy):
    \"\"\"Example strategy\"\"\"
    
    def __init__(self):
        super().__init__()
        self.name = "My Strategy"
    
    def on_data(self, data):
        \"\"\"Called on each data point\"\"\"
        # Implement your strategy logic here
        pass


def main():
    \"\"\"Main function\"\"\"
    print("Welcome to {project_name}!")
    
    # Initialize paper trading
    config = BrokerConfig(
        broker_name="paper_trading",
        api_key="demo",
        api_secret="demo",
        paper_trading=True,
        initial_capital=1000000.0
    )
    
    broker = PaperTradingBroker(config)
    
    # Create and run strategy
    strategy = MyStrategy()
    
    print("Strategy initialized. Ready for backtesting!")
    print("Edit this file to implement your trading strategy.")


if __name__ == "__main__":
    main()
""".format(project_name=project_name)
    
    (project_dir / "main.py").write_text(main_py)
    
    # Create requirements.txt
    requirements = """backtest-genie>=1.0.0
# Add your additional requirements here
"""
    (project_dir / "requirements.txt").write_text(requirements)
    
    # Create README.md
    readme = f"""# {project_name}

A BacktestGenie trading project.

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Run the main script:
```bash
python main.py
```

## Project Structure

- `strategies/` - Your trading strategies
- `data/` - Market data files
- `results/` - Backtest results and reports
- `config/` - Configuration files
- `main.py` - Main entry point

## Getting Started

Edit `main.py` to implement your trading strategy. See the BacktestGenie documentation for more details:
https://docs.backtestgenie.com

## Examples

Run BacktestGenie examples:
```bash
backtest-genie examples --list
backtest-genie examples --run basic_backtest_example
```
"""
    
    (project_dir / "README.md").write_text(readme)
    
    print(f"✅ Created new BacktestGenie project: {project_name}")
    print(f"📁 Project directory: {project_dir.absolute()}")
    print("\nNext steps:")
    print(f"1. cd {project_name}")
    print("2. pip install -r requirements.txt")
    print("3. python main.py")


def cmd_test(args):
    """Run tests"""
    try:
        import pytest
        
        # Find tests directory
        tests_dir = Path(__file__).parent.parent / "tests"
        if not tests_dir.exists():
            print("Tests directory not found!")
            return
        
        # Run pytest
        pytest_args = [str(tests_dir)]
        if args.verbose:
            pytest_args.append("-v")
        if args.coverage:
            pytest_args.extend(["--cov=backtest_genie", "--cov-report=html"])
        
        pytest.main(pytest_args)
        
    except ImportError:
        print("pytest not installed. Install with: pip install 'backtest-genie[dev]'")


def cmd_docs(args):
    """Generate or serve documentation"""
    docs_dir = Path(__file__).parent.parent / "docs"
    
    if args.build:
        try:
            import sphinx
            os.system(f"sphinx-build -b html {docs_dir} {docs_dir}/_build/html")
            print("Documentation built successfully!")
            print(f"Open: {docs_dir}/_build/html/index.html")
        except ImportError:
            print("Sphinx not installed. Install with: pip install 'backtest-genie[docs]'")
    
    elif args.serve:
        try:
            import http.server
            import socketserver
            
            docs_build = docs_dir / "_build" / "html"
            if not docs_build.exists():
                print("Documentation not built. Run: backtest-genie docs --build")
                return
            
            os.chdir(docs_build)
            with socketserver.TCPServer(("", 8000), http.server.SimpleHTTPRequestHandler) as httpd:
                print("Serving documentation at http://localhost:8000")
                print("Press Ctrl+C to stop")
                httpd.serve_forever()
                
        except KeyboardInterrupt:
            print("\nDocumentation server stopped.")


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        prog="backtest-genie",
        description="BacktestGenie - Professional-grade backtesting and algorithmic trading platform",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  backtest-genie version                    # Show version
  backtest-genie examples --list           # List examples
  backtest-genie examples --run basic      # Run example
  backtest-genie init my-project           # Create new project
  backtest-genie test --coverage           # Run tests with coverage
  backtest-genie docs --build              # Build documentation
        """
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output"
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Version command
    version_parser = subparsers.add_parser("version", help="Show version information")
    version_parser.set_defaults(func=cmd_version)
    
    # Examples command
    examples_parser = subparsers.add_parser("examples", help="Manage examples")
    examples_parser.add_argument("--list", action="store_true", help="List available examples")
    examples_parser.add_argument("--run", help="Run specific example")
    examples_parser.set_defaults(func=cmd_examples)
    
    # Init command
    init_parser = subparsers.add_parser("init", help="Initialize new project")
    init_parser.add_argument("name", help="Project name")
    init_parser.set_defaults(func=cmd_init)
    
    # Test command
    test_parser = subparsers.add_parser("test", help="Run tests")
    test_parser.add_argument("--coverage", action="store_true", help="Generate coverage report")
    test_parser.set_defaults(func=cmd_test)
    
    # Docs command
    docs_parser = subparsers.add_parser("docs", help="Documentation")
    docs_parser.add_argument("--build", action="store_true", help="Build documentation")
    docs_parser.add_argument("--serve", action="store_true", help="Serve documentation")
    docs_parser.set_defaults(func=cmd_docs)
    
    # Parse arguments
    args = parser.parse_args()
    
    # Setup logging
    setup_logging(args.verbose)
    
    # Execute command
    if hasattr(args, 'func'):
        args.func(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()