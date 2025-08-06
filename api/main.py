# api/main.py

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import uvicorn
from typing import List
import json

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import routers
from api.routers import backtest, data, strategies, indicators, portfolio, reports, auth, optimization

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket connected. Total connections: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        logger.info(f"WebSocket disconnected. Total connections: {len(self.active_connections)}")

    async def send_personal_message(self, message: str, websocket: WebSocket):
        await websocket.send_text(message)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            await connection.send_text(message)

manager = ConnectionManager()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting Backtest Genie API...")
    logger.info("Initializing database connections...")
    logger.info("Loading ML models...")
    yield
    # Shutdown
    logger.info("Shutting down Backtest Genie API...")
    logger.info("Closing database connections...")
    logger.info("Cleanup complete")

# Create FastAPI app
app = FastAPI(
    title="Backtest Genie API",
    description="Open source backtesting engine for Indian and global markets",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],  # React/Vite dev servers
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(backtest.router, prefix="/api/v1/backtest", tags=["Backtest"])
app.include_router(data.router, prefix="/api/v1/data", tags=["Data Management"])
app.include_router(strategies.router, prefix="/api/v1/strategies", tags=["Strategies"])
app.include_router(indicators.router, prefix="/api/v1/indicators", tags=["Indicators"])
app.include_router(portfolio.router, prefix="/api/v1/portfolio", tags=["Portfolio"])
app.include_router(optimization.router, prefix="/api/v1/optimization", tags=["Optimization"])
app.include_router(reports.router, prefix="/api/v1/reports", tags=["Reports"])

# Root endpoint
@app.get("/")
async def root():
    return {
        "message": "Welcome to Backtest Genie API",
        "version": "1.0.0",
        "documentation": "/docs",
        "health": "ok"
    }

# Health check endpoint
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": "2024-01-01T00:00:00Z",
        "version": "1.0.0"
    }

# WebSocket endpoint for real-time updates
@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    await manager.connect(websocket)
    await manager.send_personal_message(
        json.dumps({"type": "connection", "message": f"Connected as {client_id}"}),
        websocket
    )
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            message = json.loads(data)
            
            # Handle different message types
            if message["type"] == "subscribe":
                # Subscribe to backtest updates
                await manager.send_personal_message(
                    json.dumps({
                        "type": "subscribed",
                        "channel": message.get("channel", "backtest_updates")
                    }),
                    websocket
                )
            elif message["type"] == "ping":
                # Respond to ping
                await manager.send_personal_message(
                    json.dumps({"type": "pong"}),
                    websocket
                )
                
    except WebSocketDisconnect:
        manager.disconnect(websocket)
        logger.info(f"Client {client_id} disconnected")

# Error handlers
@app.exception_handler(404)
async def not_found_handler(request, exc):
    return JSONResponse(
        status_code=404,
        content={"detail": "Resource not found"}
    )

@app.exception_handler(500)
async def internal_error_handler(request, exc):
    logger.error(f"Internal server error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )

if __name__ == "__main__":
    uvicorn.run(
        "api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )

# ===========================
# api/routers/backtest.py
# ===========================

from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends, Query
from typing import List, Optional
from uuid import uuid4
import asyncio
from datetime import datetime

from api.models.backtest import (
    BacktestRequest, BacktestResponse, BacktestStatus,
    BacktestResult, BacktestListResponse
)
from api.services.backtest_service import BacktestService
from api.dependencies import get_backtest_service, get_current_user

router = APIRouter()

# In-memory storage for demo (use Redis/Database in production)
backtest_jobs = {}

@router.post("/run", response_model=BacktestResponse)
async def run_backtest(
    request: BacktestRequest,
    background_tasks: BackgroundTasks,
    service: BacktestService = Depends(get_backtest_service),
    current_user: dict = Depends(get_current_user)
):
    """
    Run a new backtest with specified parameters
    
    - **strategy_name**: Name of the strategy to run
    - **symbols**: List of symbols to backtest
    - **start_date**: Start date for backtest period
    - **end_date**: End date for backtest period
    - **initial_capital**: Starting capital amount
    - **parameters**: Strategy-specific parameters
    """
    try:
        # Generate unique backtest ID
        backtest_id = str(uuid4())
        
        # Store initial status
        backtest_jobs[backtest_id] = {
            "status": BacktestStatus.PENDING,
            "created_at": datetime.utcnow(),
            "user_id": current_user["user_id"],
            "request": request.dict()
        }
        
        # Run backtest in background
        background_tasks.add_task(
            service.run_backtest_async,
            backtest_id,
            request,
            backtest_jobs
        )
        
        return BacktestResponse(
            backtest_id=backtest_id,
            status=BacktestStatus.PENDING,
            message="Backtest queued for execution"
        )
        
    except Exception as e:
        logger.error(f"Error starting backtest: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/status/{backtest_id}", response_model=BacktestResponse)
async def get_backtest_status(
    backtest_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get the current status of a backtest job"""
    if backtest_id not in backtest_jobs:
        raise HTTPException(status_code=404, detail="Backtest not found")
    
    job = backtest_jobs[backtest_id]
    
    # Check user authorization
    if job["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    return BacktestResponse(
        backtest_id=backtest_id,
        status=job["status"],
        message=job.get("message", ""),
        progress=job.get("progress", 0)
    )

@router.get("/results/{backtest_id}", response_model=BacktestResult)
async def get_backtest_results(
    backtest_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get the results of a completed backtest"""
    if backtest_id not in backtest_jobs:
        raise HTTPException(status_code=404, detail="Backtest not found")
    
    job = backtest_jobs[backtest_id]
    
    # Check user authorization
    if job["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    if job["status"] != BacktestStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail=f"Backtest not completed. Current status: {job['status']}"
        )
    
    return job["results"]

@router.get("/list", response_model=BacktestListResponse)
async def list_backtests(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    status: Optional[BacktestStatus] = None,
    current_user: dict = Depends(get_current_user)
):
    """List all backtests for the current user"""
    user_backtests = [
        {
            "backtest_id": bid,
            "status": job["status"],
            "created_at": job["created_at"],
            "strategy_name": job["request"]["strategy_name"],
            "symbols": job["request"]["symbols"]
        }
        for bid, job in backtest_jobs.items()
        if job["user_id"] == current_user["user_id"]
        and (status is None or job["status"] == status)
    ]
    
    # Sort by created_at descending
    user_backtests.sort(key=lambda x: x["created_at"], reverse=True)
    
    # Pagination
    total = len(user_backtests)
    items = user_backtests[skip : skip + limit]
    
    return BacktestListResponse(
        items=items,
        total=total,
        skip=skip,
        limit=limit
    )

@router.delete("/{backtest_id}")
async def cancel_backtest(
    backtest_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Cancel a running backtest"""
    if backtest_id not in backtest_jobs:
        raise HTTPException(status_code=404, detail="Backtest not found")
    
    job = backtest_jobs[backtest_id]
    
    # Check user authorization
    if job["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    if job["status"] in [BacktestStatus.COMPLETED, BacktestStatus.FAILED]:
        raise HTTPException(status_code=400, detail="Cannot cancel completed backtest")
    
    job["status"] = BacktestStatus.CANCELLED
    job["message"] = "Backtest cancelled by user"
    
    return {"message": "Backtest cancelled successfully"}

@router.post("/compare")
async def compare_backtests(
    backtest_ids: List[str],
    current_user: dict = Depends(get_current_user)
):
    """Compare results from multiple backtests"""
    results = []
    
    for backtest_id in backtest_ids:
        if backtest_id not in backtest_jobs:
            continue
            
        job = backtest_jobs[backtest_id]
        
        # Check authorization
        if job["user_id"] != current_user["user_id"]:
            continue
            
        if job["status"] == BacktestStatus.COMPLETED:
            results.append({
                "backtest_id": backtest_id,
                "strategy_name": job["request"]["strategy_name"],
                "metrics": job["results"]["summary"]
            })
    
    if not results:
        raise HTTPException(status_code=404, detail="No valid backtests found")
    
    return {
        "comparison": results,
        "best_by_return": max(results, key=lambda x: x["metrics"]["total_return"]),
        "best_by_sharpe": max(results, key=lambda x: x["metrics"]["sharpe_ratio"])
    }