#!/usr/bin/env python3
"""
Production Deployment Example

This example demonstrates the complete production deployment setup
for Backtest Genie, including:

1. Docker containerization
2. Multi-service orchestration
3. Load balancing and reverse proxy
4. Database and caching
5. Monitoring and logging
6. Security and SSL
7. Backup and disaster recovery
8. CI/CD pipeline integration
"""

import os
import subprocess
import sys
import time
import requests
import json
from datetime import datetime
from typing import Dict, List, Any

def check_prerequisites():
    """Check if all prerequisites are installed"""
    print("🔍 Checking prerequisites...")
    
    prerequisites = {
        'docker': 'docker --version',
        'docker-compose': 'docker-compose --version',
        'curl': 'curl --version',
        'openssl': 'openssl version'
    }
    
    missing = []
    
    for tool, command in prerequisites.items():
        try:
            result = subprocess.run(command.split(), capture_output=True, text=True)
            if result.returncode == 0:
                print(f"  ✅ {tool}: {result.stdout.strip().split()[0:3]}")
            else:
                missing.append(tool)
        except FileNotFoundError:
            missing.append(tool)
    
    if missing:
        print(f"  ❌ Missing prerequisites: {', '.join(missing)}")
        print("  Please install the missing tools and try again.")
        return False
    
    print("  ✅ All prerequisites satisfied")
    return True


def generate_ssl_certificates():
    """Generate self-signed SSL certificates for development"""
    print("🔐 Generating SSL certificates...")
    
    ssl_dir = "docker/ssl"
    os.makedirs(ssl_dir, exist_ok=True)
    
    # Generate private key
    subprocess.run([
        'openssl', 'genrsa', '-out', f'{ssl_dir}/key.pem', '2048'
    ], check=True)
    
    # Generate certificate
    subprocess.run([
        'openssl', 'req', '-new', '-x509', '-key', f'{ssl_dir}/key.pem',
        '-out', f'{ssl_dir}/cert.pem', '-days', '365', '-subj',
        '/C=IN/ST=Maharashtra/L=Mumbai/O=BacktestGenie/CN=localhost'
    ], check=True)
    
    print("  ✅ SSL certificates generated")


def create_environment_file():
    """Create .env file with production settings"""
    print("⚙️ Creating environment configuration...")
    
    env_content = f"""# Backtest Genie Production Environment
# Generated on {datetime.now().isoformat()}

# Security
SECRET_KEY={os.urandom(32).hex()}
JWT_SECRET_KEY={os.urandom(32).hex()}

# Database
POSTGRES_PASSWORD={os.urandom(16).hex()}

# Redis
REDIS_PASSWORD={os.urandom(16).hex()}

# Monitoring
GRAFANA_PASSWORD=admin123

# Application
FLASK_ENV=production
WORKERS=4
MAX_REQUESTS=1000

# Logging
LOG_LEVEL=INFO
LOG_FORMAT=json

# Features
ENABLE_MONITORING=true
ENABLE_BACKUP=true
ENABLE_SSL=true
"""
    
    with open('docker/.env', 'w') as f:
        f.write(env_content)
    
    print("  ✅ Environment file created")


def create_monitoring_configs():
    """Create monitoring configuration files"""
    print("📊 Creating monitoring configurations...")
    
    # Prometheus configuration
    prometheus_config = """
global:
  scrape_interval: 15s
  evaluation_interval: 15s

rule_files:
  # - "first_rules.yml"
  # - "second_rules.yml"

scrape_configs:
  - job_name: 'prometheus'
    static_configs:
      - targets: ['localhost:9090']

  - job_name: 'backtest-genie'
    static_configs:
      - targets: ['app:8000']
    metrics_path: '/metrics'
    scrape_interval: 30s

  - job_name: 'nginx'
    static_configs:
      - targets: ['nginx:8080']
    metrics_path: '/nginx_status'
    scrape_interval: 30s

  - job_name: 'postgres'
    static_configs:
      - targets: ['db:5432']
    scrape_interval: 30s

  - job_name: 'redis'
    static_configs:
      - targets: ['redis:6379']
    scrape_interval: 30s
"""
    
    with open('docker/prometheus.yml', 'w') as f:
        f.write(prometheus_config)
    
    # Grafana datasource configuration
    os.makedirs('docker/grafana/datasources', exist_ok=True)
    
    grafana_datasource = """
apiVersion: 1

datasources:
  - name: Prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
    editable: true
"""
    
    with open('docker/grafana/datasources/prometheus.yml', 'w') as f:
        f.write(grafana_datasource)
    
    # Grafana dashboard configuration
    os.makedirs('docker/grafana/dashboards', exist_ok=True)
    
    dashboard_config = """
apiVersion: 1

providers:
  - name: 'default'
    orgId: 1
    folder: ''
    type: file
    disableDeletion: false
    updateIntervalSeconds: 10
    allowUiUpdates: true
    options:
      path: /etc/grafana/provisioning/dashboards
"""
    
    with open('docker/grafana/dashboards/dashboard.yml', 'w') as f:
        f.write(dashboard_config)
    
    print("  ✅ Monitoring configurations created")


def create_backup_script():
    """Create database backup script"""
    print("💾 Creating backup script...")
    
    backup_script = """#!/bin/bash
set -e

# Backup configuration
BACKUP_DIR="/backup"
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="backtest_genie_backup_${DATE}.sql"

# Create backup directory
mkdir -p $BACKUP_DIR

# Perform database backup
echo "Starting database backup..."
pg_dump -h db -U postgres -d backtest_genie > "$BACKUP_DIR/$BACKUP_FILE"

# Compress backup
gzip "$BACKUP_DIR/$BACKUP_FILE"

echo "Backup completed: $BACKUP_FILE.gz"

# Clean up old backups (keep last 7 days)
find $BACKUP_DIR -name "*.gz" -mtime +7 -delete

echo "Backup cleanup completed"
"""
    
    with open('docker/backup-script.sh', 'w') as f:
        f.write(backup_script)
    
    # Make script executable
    os.chmod('docker/backup-script.sh', 0o755)
    
    print("  ✅ Backup script created")


def create_database_init_script():
    """Create database initialization script"""
    print("🗄️ Creating database initialization script...")
    
    init_script = """
-- Backtest Genie Database Initialization
-- Generated on """ + datetime.now().isoformat() + """

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Create application user
CREATE USER backtest_app WITH PASSWORD 'app_password_change_me';

-- Grant permissions
GRANT CONNECT ON DATABASE backtest_genie TO backtest_app;
GRANT USAGE ON SCHEMA public TO backtest_app;
GRANT CREATE ON SCHEMA public TO backtest_app;

-- Create initial tables
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) DEFAULT 'trader',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP,
    active BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id INTEGER REFERENCES users(id),
    token_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL,
    ip_address INET,
    user_agent TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    action VARCHAR(100) NOT NULL,
    resource VARCHAR(100),
    details JSONB,
    ip_address INET,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes
CREATE INDEX idx_users_username ON users(username);
CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_sessions_token ON sessions(token_hash);
CREATE INDEX idx_sessions_user ON sessions(user_id);
CREATE INDEX idx_audit_user ON audit_log(user_id);
CREATE INDEX idx_audit_timestamp ON audit_log(timestamp);

-- Insert default admin user
INSERT INTO users (username, email, password_hash, role) 
VALUES ('admin', 'admin@backtestgenie.com', 
        '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewdBPj/RK.PJ/..G', 
        'admin')
ON CONFLICT (username) DO NOTHING;

COMMIT;
"""
    
    with open('docker/init-db.sql', 'w') as f:
        f.write(init_script)
    
    print("  ✅ Database initialization script created")


def deploy_services():
    """Deploy all services using Docker Compose"""
    print("🚀 Deploying services...")
    
    # Change to docker directory
    os.chdir('docker')
    
    try:
        # Pull latest images
        print("  📥 Pulling latest images...")
        subprocess.run(['docker-compose', 'pull'], check=True)
        
        # Build application image
        print("  🔨 Building application image...")
        subprocess.run(['docker-compose', 'build', '--no-cache'], check=True)
        
        # Start services
        print("  🏃 Starting services...")
        subprocess.run(['docker-compose', 'up', '-d'], check=True)
        
        print("  ✅ Services deployed successfully")
        
    except subprocess.CalledProcessError as e:
        print(f"  ❌ Deployment failed: {e}")
        return False
    
    finally:
        # Return to original directory
        os.chdir('..')
    
    return True


def wait_for_services():
    """Wait for services to be ready"""
    print("⏳ Waiting for services to be ready...")
    
    services = {
        'Application': 'http://localhost:8000/health',
        'Prometheus': 'http://localhost:9090/-/ready',
        'Grafana': 'http://localhost:3000/api/health',
        'Kibana': 'http://localhost:5601/api/status'
    }
    
    max_retries = 30
    retry_delay = 10
    
    for service_name, health_url in services.items():
        print(f"  🔍 Checking {service_name}...")
        
        for attempt in range(max_retries):
            try:
                response = requests.get(health_url, timeout=5)
                if response.status_code == 200:
                    print(f"    ✅ {service_name} is ready")
                    break
            except requests.exceptions.RequestException:
                pass
            
            if attempt < max_retries - 1:
                print(f"    ⏳ {service_name} not ready, retrying in {retry_delay}s...")
                time.sleep(retry_delay)
            else:
                print(f"    ⚠️ {service_name} may not be ready (timeout)")
    
    print("  ✅ Service readiness check completed")


def run_health_checks():
    """Run comprehensive health checks"""
    print("🏥 Running health checks...")
    
    checks = [
        {
            'name': 'Application Health',
            'url': 'http://localhost:8000/health',
            'expected_status': 200
        },
        {
            'name': 'API Status',
            'url': 'http://localhost:8000/api/v1/status',
            'expected_status': 200
        },
        {
            'name': 'Database Connection',
            'url': 'http://localhost:8000/health',
            'expected_status': 200,
            'check_content': 'database'
        },
        {
            'name': 'Redis Connection',
            'url': 'http://localhost:8000/health',
            'expected_status': 200,
            'check_content': 'cache'
        }
    ]
    
    all_passed = True
    
    for check in checks:
        try:
            response = requests.get(check['url'], timeout=10)
            
            if response.status_code == check['expected_status']:
                if 'check_content' in check:
                    content = response.json()
                    if check['check_content'] in str(content):
                        print(f"  ✅ {check['name']}: PASS")
                    else:
                        print(f"  ❌ {check['name']}: FAIL (content check)")
                        all_passed = False
                else:
                    print(f"  ✅ {check['name']}: PASS")
            else:
                print(f"  ❌ {check['name']}: FAIL (status {response.status_code})")
                all_passed = False
                
        except Exception as e:
            print(f"  ❌ {check['name']}: FAIL ({str(e)})")
            all_passed = False
    
    if all_passed:
        print("  ✅ All health checks passed")
    else:
        print("  ⚠️ Some health checks failed")
    
    return all_passed


def show_deployment_summary():
    """Show deployment summary and access information"""
    print("\n" + "="*80)
    print("🎉 DEPLOYMENT COMPLETED")
    print("="*80)
    
    print("\n📋 Service Access Information:")
    print("┌─────────────────────┬─────────────────────┬──────────────────────┐")
    print("│ Service             │ URL                 │ Credentials          │")
    print("├─────────────────────┼─────────────────────┼──────────────────────┤")
    print("│ Main Application    │ https://localhost   │ admin/admin123       │")
    print("│ API Documentation   │ https://localhost   │ Same as above        │")
    print("│                     │ /docs               │                      │")
    print("│ Grafana Dashboards  │ http://localhost    │ admin/admin123       │")
    print("│                     │ :3000               │                      │")
    print("│ Prometheus Metrics  │ http://localhost    │ No auth required     │")
    print("│                     │ :9090               │                      │")
    print("│ Kibana Logs         │ http://localhost    │ No auth required     │")
    print("│                     │ :5601               │                      │")
    print("└─────────────────────┴─────────────────────┴──────────────────────┘")
    
    print("\n🔧 Management Commands:")
    print("  View logs:           docker-compose -f docker/docker-compose.yml logs -f")
    print("  Stop services:       docker-compose -f docker/docker-compose.yml down")
    print("  Restart services:    docker-compose -f docker/docker-compose.yml restart")
    print("  Scale app:           docker-compose -f docker/docker-compose.yml up -d --scale app=3")
    print("  Database backup:     docker-compose -f docker/docker-compose.yml run backup")
    
    print("\n📊 Monitoring:")
    print("  • System metrics available in Grafana")
    print("  • Application logs in Kibana")
    print("  • Prometheus metrics at /metrics endpoint")
    print("  • Health checks at /health endpoint")
    
    print("\n🔐 Security Features:")
    print("  • SSL/TLS encryption enabled")
    print("  • Rate limiting configured")
    print("  • Security headers applied")
    print("  • Database credentials secured")
    print("  • JWT token authentication")
    
    print("\n🚀 Production Readiness:")
    print("  • Load balancing with Nginx")
    print("  • Database connection pooling")
    print("  • Redis caching layer")
    print("  • Background task processing")
    print("  • Automated backups")
    print("  • Health monitoring")
    print("  • Log aggregation")
    
    print("\n⚠️ Next Steps:")
    print("  1. Update default passwords in production")
    print("  2. Configure proper SSL certificates")
    print("  3. Set up external backup storage")
    print("  4. Configure alerting rules")
    print("  5. Set up CI/CD pipeline")
    print("  6. Configure domain name and DNS")
    print("  7. Set up monitoring alerts")
    print("  8. Review security settings")


def main():
    """Main deployment function"""
    print("BACKTEST GENIE - PRODUCTION DEPLOYMENT")
    print("=" * 80)
    print("This script will deploy Backtest Genie in production mode")
    print("with all necessary services and monitoring.")
    print("=" * 80)
    
    try:
        # Step 1: Check prerequisites
        if not check_prerequisites():
            sys.exit(1)
        
        # Step 2: Generate SSL certificates
        generate_ssl_certificates()
        
        # Step 3: Create environment configuration
        create_environment_file()
        
        # Step 4: Create monitoring configurations
        create_monitoring_configs()
        
        # Step 5: Create backup script
        create_backup_script()
        
        # Step 6: Create database initialization
        create_database_init_script()
        
        # Step 7: Deploy services
        if not deploy_services():
            sys.exit(1)
        
        # Step 8: Wait for services to be ready
        wait_for_services()
        
        # Step 9: Run health checks
        health_passed = run_health_checks()
        
        # Step 10: Show deployment summary
        show_deployment_summary()
        
        if health_passed:
            print("\n🎉 Deployment completed successfully!")
            print("Your Backtest Genie instance is ready for production use.")
        else:
            print("\n⚠️ Deployment completed with warnings.")
            print("Please check the failed health checks and resolve any issues.")
        
    except KeyboardInterrupt:
        print("\n\n❌ Deployment cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Deployment failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()