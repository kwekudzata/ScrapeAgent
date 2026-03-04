import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.memory import MemoryJobStore
from datetime import datetime, timedelta
from typing import Dict, Optional, List
import uuid
import logging

from models import ScheduleRequest, ScheduleStatus, ScrapeRequest, OutputFormat
from scraper import scrape
from rate_limiter import rate_limiter, robots_checker
from config import settings
from sms import send_message
import threading

logger = logging.getLogger(__name__)

class ScheduleManager:
    def __init__(self):
        self.scheduler = AsyncIOScheduler(
            jobstores={'default': MemoryJobStore()},
            job_defaults={
                'coalesce': False,      # Don't combine missed runs
                'max_instances': 1,      # Only one instance per schedule
                'misfire_grace_time': 60 # Allow 60s delay
            }
        )
        self.schedules: Dict[str, ScheduleStatus] = {}
        self.running = False
    
    def start(self):
        if not self.running:
            self.scheduler.start()
            self.running = True
            logger.info("Scheduler started.")
    
    def shutdown(self):
        if self.running:
            self.scheduler.shutdown()
            self.running = False
            logger.info("Scheduler shutdown.")
    
    def create_schedule(self, request: ScheduleRequest) -> str:
        schedule_id = str(uuid.uuid4())
        
        # Calculate first run (immediate)
        first_run = datetime.now()
        
        # Create schedule status
        status = ScheduleStatus(
            id=schedule_id,
            url=request.url,
            task=request.query,
            interval=request.interval_minutes,
            status="active",
            next_run=first_run,
            runs_completed=0,
            max_runs=request.max_runs,
            stop_time=request.stop_time,
            created_at=datetime.now(),
            results=[],
            failed_runs=0,
            last_run_status="pending",
            target_phone_number=request.target_phone_number,
            delivery_method=request.delivery_method,
            output_format=request.output_format,
            use_llm=request.use_llm
        )
        
        self.schedules[schedule_id] = status
        
        # Add job to scheduler
        self.scheduler.add_job(
            func=self.execute_task,
            trigger='interval',
            minutes=request.interval_minutes,
            id=schedule_id,
            args=[schedule_id],
            next_run_time=first_run,
            replace_existing=True
        )
        
        return schedule_id
    
    async def execute_task(self, schedule_id: str):
        """Execute a single scheduled task"""
        schedule = self.schedules.get(schedule_id)
        if not schedule or schedule.status != "active":
            return
        
        try:
            schedule.last_run_status = "running"
            
            # Check robots.txt
            allowed = await robots_checker.is_allowed(schedule.url, settings.USER_AGENT)
            if not allowed:
                raise Exception("Blocked by robots.txt")

            # Rate limit
            await rate_limiter.acquire(str(schedule.url))

            # Create request from schedule data
            request = ScrapeRequest(
                url=schedule.url,
                query=schedule.task,
                output_format=OutputFormat.JSON,
            )
            
            # Execute scraping
            result_dict = await scrape(request)
            
            # Formulate the response object manually or use dict
            is_success = "error" not in result_dict or not result_dict["error"]
            
            # Send SMS/WhatsApp if requested
            if is_success and schedule.target_phone_number:
                # Basic formatting for the SMS message, inspired by main.py
                msg_body = f"Scheduled Scrape Complete for {schedule.url}\n\n"
                
                if schedule.output_format == OutputFormat.MARKDOWN:
                    msg_body += result_dict.get("markdown", str(result_dict))[:1000]
                elif schedule.output_format == OutputFormat.TEXT:
                    msg_body += result_dict.get("raw_text_snippet", str(result_dict))[:1000]
                else:
                    msg_body += str(result_dict)[:1000]
                    
                msg_body += f"\n\nRun {schedule.runs_completed + 1} completed."
                
                # send_message is synchronous — run in a thread to avoid blocking
                threading.Thread(
                    target=send_message,
                    args=(schedule.target_phone_number, msg_body, schedule.delivery_method),
                    daemon=True
                ).start()
            
            # Store result with timestamp
            schedule.results.append({
                "run_number": schedule.runs_completed + 1,
                "timestamp": datetime.now().isoformat(),
                "result": result_dict,
                "success": is_success
            })
            
            # Keep only last 100 results
            if len(schedule.results) > 100:
                schedule.results = schedule.results[-100:]
            
            schedule.runs_completed += 1
            schedule.last_run_status = "success" if is_success else "failed"
            schedule.failed_runs = 0 if is_success else schedule.failed_runs + 1
            
            job = self.scheduler.get_job(schedule_id)
            if job and job.next_run_time:
                # job.next_run_time is timezone-aware, while datetime.now() is naive by default unless configured
                # apscheduler typically returns timezone-aware datetimes
                # Let's clean it up to string or convert to naive
                schedule.next_run = job.next_run_time.replace(tzinfo=None)
            
            # Check stop conditions
            await self._check_stop_conditions(schedule_id)
            
        except Exception as e:
            logger.error(f"Scheduled task {schedule_id} failed: {e}")
            schedule.failed_runs += 1
            schedule.last_run_status = "failed"
            
            schedule.results.append({
                "run_number": schedule.runs_completed + 1,
                "timestamp": datetime.now().isoformat(),
                "result": {"error": str(e)},
                "success": False
            })
            
            job = self.scheduler.get_job(schedule_id)
            if job and job.next_run_time:
                schedule.next_run = job.next_run_time.replace(tzinfo=None)
            
            # Stop after 3 consecutive failures
            if schedule.failed_runs >= 3:
                await self.stop_schedule(schedule_id, "failed")
    
    async def _check_stop_conditions(self, schedule_id: str):
        """Check if schedule should stop"""
        schedule = self.schedules.get(schedule_id)
        if not schedule:
            return
        
        # Check max runs
        if schedule.max_runs and schedule.runs_completed >= schedule.max_runs:
            await self.stop_schedule(schedule_id, "completed")
        
        # Check stop time
        if schedule.stop_time and datetime.now() >= schedule.stop_time:
            await self.stop_schedule(schedule_id, "completed")
    
    async def stop_schedule(self, schedule_id: str, reason: str = "manual"):
        """Stop a schedule"""
        schedule = self.schedules.get(schedule_id)
        if schedule:
            schedule.status = "stopped" if reason == "manual" else "completed"
            if reason == "failed":
                schedule.status = "failed"
            
        # Remove job from scheduler
        try:
            self.scheduler.remove_job(schedule_id)
        except Exception:
            pass
    
    def get_schedule(self, schedule_id: str) -> Optional[ScheduleStatus]:
        return self.schedules.get(schedule_id)
    
    def list_schedules(self, active_only: bool = True) -> List[ScheduleStatus]:
        if active_only:
            return [s for s in self.schedules.values() if s.status == "active"]
        return list(self.schedules.values())
    
    def clear_results(self, schedule_id: str):
        """Clear results for a schedule"""
        if schedule_id in self.schedules:
            self.schedules[schedule_id].results = []

schedule_manager = ScheduleManager()
