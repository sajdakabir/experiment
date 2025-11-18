import json

async def send_outbound_call(payload: dict) -> bool:
    """Send outbound call using Superu API"""
    url = "https://voip-middlware.superu.ai/campaign/outbound/create_call/pluto"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload) as response:
                if response.status == 200:
                    logger.info("Call request sent successfully.")
                    return True
                else:
                    logger.error(f"Call request failed: {response.status} {await response.text()}")
                    return False
    except Exception as e:
        logger.error(f"Call request error: {e}")
        return False

def get_call_payload():
    """Get call payload from environment variables or hardcoded for test"""
    return {
        "api_key": os.getenv("CALL_API_KEY", "SFXWv0pFniMEXpCB7OEg0Nh8k7"),
        "assistant_id": os.getenv("CALL_ASSISTANT_ID", "c07e0ed0-14a9-47a1-bc22-e2f01b0e8677"),
        "campaign_id": os.getenv("CALL_CAMPAIGN_ID", "lyhg"),
        "to": os.getenv("CALL_TO", "919883734924"),
        "from": os.getenv("CALL_FROM", "912261891059"),
        "customer_name": os.getenv("CALL_CUSTOMER_NAME", "sajda"),
        "customer_id": os.getenv("CALL_CUSTOMER_ID", ",jhgh")
    }

def send_test_call():
    """Send a test outbound call using Superu API"""
    print("Sending test call...")
    payload = get_call_payload()
    print(f"Payload: {json.dumps(payload)}")
    try:
        loop = asyncio.get_event_loop()
        result = loop.run_until_complete(send_outbound_call(payload))
        if result:
            print("Test call sent successfully.")
        else:
            print("Test call failed.")
    except Exception as e:
        print(f"Failed to send test call: {e}")
#!/usr/bin/env python3

import asyncio
import aiohttp
import feedparser
import hashlib
from datetime import datetime
from typing import Dict, List, Optional
import re
import os
import logging
from collections import defaultdict
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class RSSFeedDiscovery:
    # Discover RSS feeds from status page URLs
    
    @staticmethod
    async def discover_rss_feed(base_url: str) -> Optional[str]:
        # Try to find RSS feed from a base status page URL
        feed_patterns = [
            '/feed.rss',
            '/rss',
            '/feed',
            '/atom.xml',
            '/feed.xml',
            '/history.rss',
            '/api/v2/incidents.rss',
            '/api/v1/incidents.rss'
        ]
        
        # Clean the base URL
        if base_url.endswith('/'):
            base_url = base_url.rstrip('/')
        
        logger.info(f"Discovering RSS feed for: {base_url}")
        
        for pattern in feed_patterns:
            feed_url = base_url + pattern
            try:
                timeout = aiohttp.ClientTimeout(total=5)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.head(feed_url) as response:
                        if response.status == 200:
                            # Verify it's actually an RSS/XML feed
                            content_type = response.headers.get('content-type', '').lower()
                            if any(ct in content_type for ct in ['xml', 'rss', 'atom']):
                                logger.info(f"✓ Found RSS feed: {feed_url}")
                                return feed_url
            except Exception:
                continue
        
        # Try GET request for feeds that don't respond to HEAD
        for pattern in feed_patterns[:3]:  # Only try most common ones with GET
            feed_url = base_url + pattern
            try:
                timeout = aiohttp.ClientTimeout(total=5)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(feed_url) as response:
                        if response.status == 200:
                            content = await response.text()
                            if any(tag in content.lower() for tag in ['<rss', '<feed', '<atom']):
                                logger.info(f"✓ Found RSS feed: {feed_url}")
                                return feed_url
            except Exception:
                continue
        
        logger.warning(f"No RSS feed found for: {base_url}")
        return None


class MonitoringStats:
    # Track monitoring statistics for insights
    
    def __init__(self):
        self.incidents_by_severity = defaultdict(int)
        self.incidents_by_provider = defaultdict(int)
        self.total_checks = 0
        self.failed_checks = 0
        self.start_time = datetime.now()
    
    def record_incident(self, provider: str, severity: str):
        self.incidents_by_severity[severity] += 1
        self.incidents_by_provider[provider] += 1
    
    def record_check(self, success: bool = True):
        self.total_checks += 1
        if not success:
            self.failed_checks += 1
    
    def get_summary(self) -> str:
        uptime = datetime.now() - self.start_time
        success_rate = ((self.total_checks - self.failed_checks) / max(self.total_checks, 1)) * 100
        
        summary = f"\n{'='*80}\n"
        summary += f"MONITORING STATISTICS\n"
        summary += f"{'='*80}\n"
        summary += f"Runtime: {uptime}\n"
        summary += f"Total Checks: {self.total_checks}\n"
        summary += f"Success Rate: {success_rate:.1f}%\n\n"
        
        if self.incidents_by_severity:
            summary += f"Incidents by Severity:\n"
            for severity, count in sorted(self.incidents_by_severity.items()):
                summary += f"  {severity.upper()}: {count}\n"
        
        if self.incidents_by_provider:
            summary += f"\nIncidents by Provider:\n"
            for provider, count in sorted(self.incidents_by_provider.items()):
                summary += f"  {provider}: {count}\n"
        
        summary += f"{'='*80}\n"
        return summary


class EmailNotifier:
    # Send email notifications using SMTP
    
    def __init__(self):
        self.enabled = False
        self.alert_email = os.getenv('ALERT_EMAIL')
        self.smtp_email = os.getenv('SMTP_EMAIL')
        self.smtp_password = os.getenv('SMTP_PASSWORD')
        self.smtp_server = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
        self.smtp_port = int(os.getenv('SMTP_PORT', '587'))
        
        if not self.alert_email:
            logger.info("Email alerts disabled (ALERT_EMAIL not set in .env)")
            return
        
        if not self.smtp_email or not self.smtp_password:
            logger.warning("Email alerts disabled (SMTP credentials not set)")
            logger.info("Add to .env: SMTP_EMAIL=your@gmail.com and SMTP_PASSWORD=your_app_password")
            return
        
        # Test SMTP connection
        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=10) as server:
                server.starttls()
                server.login(self.smtp_email, self.smtp_password)
            
            self.enabled = True
            logger.info(f"✓ Email alerts enabled for: {self.alert_email}")
            
        except Exception as e:
            logger.error(f"Failed to connect to SMTP server: {e}")
            logger.info("Check your SMTP_EMAIL and SMTP_PASSWORD in .env")
    
    def send_alert(self, update: Dict):
        """Send email alert via SMTP"""
        if not self.enabled:
            return
        
        # Only send emails for critical/degraded incidents
        if update['severity'] not in ['critical', 'degraded']:
            return
        
        try:
            # Create message
            msg = MIMEMultipart('alternative')
            msg['From'] = self.smtp_email
            msg['To'] = self.alert_email
            msg['Subject'] = f"🚨 [{update['severity'].upper()}] {update['provider']} - {update['title']}"
            
            # Plain text body
            text_body = f"""
OpenAI Status Alert

Provider: {update['provider']}
Service: {update['title']}
Severity: {update['severity'].upper()}
Type: {'Update to existing incident' if update['is_update'] else 'New incident'}

Status:
{update['summary']}

Affected Services: {', '.join(update['affected_services']) if update['affected_services'] else 'N/A'}

More details: {update['link']}

Time: {update['published']}

---
Automated alert from OpenAI Status Monitor
"""
            
            # HTML body for better formatting
            html_body = f"""
<html>
  <body style="font-family: Arial, sans-serif;">
    <h2 style="color: {'#dc3545' if update['severity'] == 'critical' else '#ffc107'};"> OpenAI Status Alert</h2>
    <table style="border-collapse: collapse; width: 100%;">
      <tr><td style="padding: 8px; border: 1px solid #ddd;"><strong>Provider:</strong></td><td style="padding: 8px; border: 1px solid #ddd;">{update['provider']}</td></tr>
      <tr><td style="padding: 8px; border: 1px solid #ddd;"><strong>Service:</strong></td><td style="padding: 8px; border: 1px solid #ddd;">{update['title']}</td></tr>
      <tr><td style="padding: 8px; border: 1px solid #ddd;"><strong>Severity:</strong></td><td style="padding: 8px; border: 1px solid #ddd; color: {'#dc3545' if update['severity'] == 'critical' else '#ffc107'};">{update['severity'].upper()}</td></tr>
      <tr><td style="padding: 8px; border: 1px solid #ddd;"><strong>Type:</strong></td><td style="padding: 8px; border: 1px solid #ddd;">{'Update to existing incident' if update['is_update'] else 'New incident'}</td></tr>
    </table>
    <h3>Status:</h3>
    <p style="background: #f8f9fa; padding: 15px; border-left: 4px solid {'#dc3545' if update['severity'] == 'critical' else '#ffc107'};">{update['summary']}</p>
    <p><strong>Affected Services:</strong> {', '.join(update['affected_services']) if update['affected_services'] else 'N/A'}</p>
    <p><strong>Time:</strong> {update['published']}</p>
    <p><a href="{update['link']}" style="background: #007bff; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">View Details</a></p>
    <hr>
    <p style="color: #6c757d; font-size: 12px;">Automated alert from OpenAI Status Monitor</p>
  </body>
</html>
"""
            
            # Attach both plain text and HTML
            msg.attach(MIMEText(text_body, 'plain'))
            msg.attach(MIMEText(html_body, 'html'))
            
            # Send with retry logic
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    with smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=10) as server:
                        server.starttls()
                        server.login(self.smtp_email, self.smtp_password)
                        server.send_message(msg)
                    
                    logger.info(f"✓ Email alert sent to {self.alert_email}")
                    break
                    
                except Exception as retry_error:
                    if attempt < max_retries - 1:
                        logger.warning(f"Email send attempt {attempt + 1} failed, retrying...")
                        import time
                        time.sleep(2 ** attempt)  # Exponential backoff
                    else:
                        raise retry_error
            
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            logger.info("Check your SMTP credentials in .env file")


class StatusMonitor:
    # Scalable status monitor using RSS feeds with auto-discovery
    
    def __init__(self, name: str, base_url: str, email_notifier: Optional[EmailNotifier] = None, stats: Optional[MonitoringStats] = None):
        self.name = name
        self.base_url = base_url
        self.feed_url = None  # Will be discovered
        self.email_notifier = email_notifier
        self.stats = stats or MonitoringStats()
        self.seen_incidents: Dict[str, str] = {}  # id -> content hash
        self.consecutive_failures = 0
        self.max_failures = 5  # Circuit breaker threshold
        self.severity_keywords = {
            'critical': ['outage', 'down', 'unavailable', 'critical', 'major incident', 'full outage'],
            'degraded': ['degraded', 'slow', 'elevated errors', 'partial'],
            'maintenance': ['maintenance', 'scheduled'],
            'resolved': ['resolved', 'fixed', 'recovered']
        }
    
    def detect_severity(self, text: str) -> str:
        # Detect incident severity from text
        text_lower = text.lower()
        for severity, keywords in self.severity_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                return severity
        return 'unknown'
    
    def get_content_hash(self, entry: Dict) -> str:
        # Generate hash of incident content to detect changes
        content = f"{entry.get('title', '')}{entry.get('summary', '')}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def extract_affected_services(self, text: str) -> List[str]:
        # Extract service names from incident text
        services = []
        patterns = [
            r'(?:API|api)[\s-]*(\w+)',
            r'(?:Chat|chat)\s*(\w+)',
            r'GPT-?\d+',
            r'(?:Embeddings?|Images?|Audio|Video|Realtime|Batch|Fine-tuning)'
        ]
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            services.extend(matches)
        return list(set(services))[:3]  # Return top 3 unique
    
    async def fetch_updates(self) -> List[Dict]:
        # Fetch and parse RSS feed with retry logic and circuit breaker
        updates = []
        
        # Auto-discover RSS feed if not already found
        if not self.feed_url:
            self.feed_url = await RSSFeedDiscovery.discover_rss_feed(self.base_url)
            if not self.feed_url:
                logger.error(f"{self.name}: No RSS feed found for {self.base_url}")
                self.stats.record_check(success=False)
                return updates
        
        # Circuit breaker - stop trying if too many failures
        if self.consecutive_failures >= self.max_failures:
            logger.error(f"{self.name}: Circuit breaker OPEN - skipping check")
            self.stats.record_check(success=False)
            return updates
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                timeout = aiohttp.ClientTimeout(total=10)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(self.feed_url) as response:
                        if response.status == 200:
                            content = await response.text()
                            feed = feedparser.parse(content)
                            
                            for entry in feed.entries:
                                incident_id = entry.get('id', entry.get('link', ''))
                                content_hash = self.get_content_hash(entry)
                                
                                # Check if this is NEW or UPDATED
                                is_new = incident_id not in self.seen_incidents
                                is_updated = (not is_new and 
                                            self.seen_incidents[incident_id] != content_hash)
                                
                                if is_new or is_updated:
                                    title = entry.get('title', 'Unknown')
                                    summary = re.sub('<[^<]+?>', '', entry.get('summary', ''))
                                    severity = self.detect_severity(f"{title} {summary}")
                                    
                                    update_data = {
                                        'id': incident_id,
                                        'provider': self.name,
                                        'title': title,
                                        'summary': summary[:300],
                                        'link': entry.get('link', ''),
                                        'published': entry.get('published', ''),
                                        'severity': severity,
                                        'affected_services': self.extract_affected_services(f"{title} {summary}"),
                                        'is_update': is_updated
                                    }
                                    
                                    updates.append(update_data)
                                    
                                    # Update tracking
                                    self.seen_incidents[incident_id] = content_hash
                                    
                                    # Record statistics
                                    self.stats.record_incident(self.name, severity)
                    
                    # Success - reset failure counter and record stats
                    self.consecutive_failures = 0
                    self.stats.record_check(success=True)
                    return updates
                        
            except asyncio.TimeoutError:
                logger.warning(f"{self.name}: Timeout on attempt {attempt + 1}/{max_retries}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 ** attempt)  # Exponential backoff
            except aiohttp.ClientError as e:
                logger.warning(f"{self.name}: Network error on attempt {attempt + 1}/{max_retries}: {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
            except Exception as e:
                logger.error(f"{self.name}: Unexpected error: {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
        
        # All retries failed
        self.consecutive_failures += 1
        self.stats.record_check(success=False)
        logger.error(f"{self.name}: All {max_retries} attempts failed (consecutive failures: {self.consecutive_failures})")
        return updates
    
    def format_output(self, update: Dict):
        # Format update for console output
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # Update type
        update_type = "UPDATE" if update['is_update'] else "NEW"
        
        # Log with appropriate level based on severity
        severity_level = {
            'critical': logging.ERROR,
            'degraded': logging.WARNING,
            'maintenance': logging.INFO,
            'resolved': logging.INFO
        }.get(update['severity'], logging.INFO)
        
        message = (
            f"\n[{timestamp}] {update_type}\n"
            f"Provider: {update['provider']}\n"
            f"Service: {update['title']}\n"
        )
        
        if update['affected_services']:
            message += f"Affected: {', '.join(update['affected_services'])}\n"
        
        message += (
            f"Severity: {update['severity'].upper()}\n"
            f"Status: {update['summary'][:200]}\n"
            f"Link: {update['link']}\n"
            f"{'-' * 80}"
        )
        
        logger.log(severity_level, message)
        
        # Send email alert for critical/degraded incidents
        if self.email_notifier and update['severity'] in ['critical', 'degraded']:
            self.email_notifier.send_alert(update)


async def monitor_provider(monitor: StatusMonitor, interval: int = 60):
    # Continuously monitor a provider
    logger.info(f"✓ Started monitoring {monitor.name}")
    
    while True:
        try:
            updates = await monitor.fetch_updates()
            
            for update in updates:
                monitor.format_output(update)
            
            await asyncio.sleep(interval)
            
        except Exception as e:
            logger.error(f"Error in monitor loop for {monitor.name}: {e}")
            await asyncio.sleep(interval)


def setup_email_alerts():
    # Setup email alerts from .env file
    notifier = EmailNotifier()
    
    if not notifier.enabled:
        logger.info("To enable email alerts:")
        logger.info("  1. Add ALERT_EMAIL=your@email.com to .env file")
        logger.info("  2. Add SMTP_EMAIL=your@gmail.com to .env file")
        logger.info("  3. Add SMTP_PASSWORD=your_app_password to .env file")
        logger.info("")
        logger.info("Get Gmail App Password: https://myaccount.google.com/apppasswords")
        return None
    
    return notifier


def setup_gmail_connection():
    # Setup Gmail SMTP connection instructions
    print("=" * 80)
    print("GMAIL SMTP SETUP INSTRUCTIONS")
    print("=" * 80 + "\n")
    
    print("Step 1: Enable 2-Factor Authentication")
    print("  https://myaccount.google.com/security")
    print("")
    print("Step 2: Generate App Password")
    print("  1. Go to: https://myaccount.google.com/apppasswords")
    print("  2. Select 'Mail' and 'Other (Custom name)'")
    print("  3. Enter: OpenAI Status Monitor")
    print("  4. Click 'Generate'")
    print("  5. Copy the 16-character password")
    print("")
    print("Step 3: Add to .env file")
    print("  ALERT_EMAIL=recipient@email.com")
    print("  SMTP_EMAIL=your@gmail.com")
    print("  SMTP_PASSWORD=xxxx xxxx xxxx xxxx  (16-char app password)")
    print("")
    print("Step 4: Test")
    print("  python app.py --test-email")
    print("")
    print("=" * 80)
    print("\nNOTE: If you use a non-Gmail email provider:")
    print("  Add these to .env:")
    print("    SMTP_SERVER=smtp.yourprovider.com")
    print("    SMTP_PORT=587")
    print("=" * 80 + "\n")


def send_test_email():
    # Send a test email to verify email alerts are working
    print("=" * 80)
    print("TEST EMAIL ALERT")
    print("=" * 80 + "\n")
    
    # Initialize notifier
    notifier = EmailNotifier()
    
    if not notifier.enabled:
        print("Email not configured. Check your .env file.")
        return
    
    print(f"Sending test email... To: {notifier.alert_email}")
    
    # Create a test incident
    test_incident = {
        'provider': 'OpenAI',
        'title': 'TEST ALERT - Chat Completions API Down',
        'severity': 'critical',
        'summary': 'This is a TEST email alert. If you receive this, your email notifications are working correctly! The OpenAI Status Monitor will send you alerts like this when there are actual critical or degraded incidents.',
        'affected_services': ['API', 'Chat', 'Completions'],
        'link': 'https://status.openai.com',
        'published': datetime.now().isoformat(),
        'is_update': False
    }
    
    # Send test email
    try:
        notifier.send_alert(test_incident)
        print("Test email sent.")
    except Exception as e:
        print(f"Failed to send test email: {e}")


async def main():
    # Main application
    import sys
    
    # Check for help
    if len(sys.argv) > 1 and sys.argv[1] in ['--help', '-h']:
        print("OpenAI Status Monitor - Usage\n")
        print("Commands:")
        print("  python app.py                 Start monitoring")
        # Removed --setup-email command from help text
        print("  python app.py --test-email    Send test email")
        print("  python app.py --help          Show this help\n")
        return
    
    # Removed --setup-email command handling
    
    # Check for test email
    if len(sys.argv) > 1 and sys.argv[1] == '--test-email':
        send_test_email()
        return

    # Check for test call
    if len(sys.argv) > 1 and sys.argv[1] == '--test-call':
        send_test_call()
        return
    
    logger.info("="  * 80)
    logger.info("OpenAI Status Monitor - Event-Based Tracking")
    logger.info("=" * 80)
    logger.info("Features:")
    logger.info("  - Event-based monitoring (RSS feeds)")
    logger.info("  - Detects NEW incidents AND updates to existing ones")
    logger.info("  - Automatic severity detection")
    logger.info("  - Service extraction")
    logger.info("  - Gmail alerts via Composio (for critical incidents)")
    logger.info("  - Scalable to 100+ providers")
    logger.info("  - Production-ready error handling & retries")
    logger.info("  - Real-time statistics tracking")
    logger.info("  - Outbound call notification (Superu API)")
    logger.info("=" * 80)
    
    # Setup email alerts from .env
    email_notifier = setup_email_alerts()
    
    # Create shared stats tracker
    stats = MonitoringStats()
    
    # Configure providers (easily add more)
    providers = [
        StatusMonitor("OpenAI", "https://status.openai.com", email_notifier, stats),
        # Add more providers here - just use base URL, RSS will be auto-discovered:
        # StatusMonitor("GitHub", "https://www.githubstatus.com", email_notifier, stats),
        # StatusMonitor("AWS", "https://status.aws.amazon.com", email_notifier, stats),
        # StatusMonitor("Anthropic", "https://status.anthropic.com", email_notifier, stats),
    ]
    
    # Start continuous monitoring
    logger.info("=" * 80)
    logger.info("Starting continuous monitoring (Press Ctrl+C to stop)...")
    logger.info("=" * 80)
    
    # Create tasks for monitoring
    monitor_tasks = [monitor_provider(provider, interval=60) for provider in providers]
    
    # Add periodic stats display (every 5 minutes)
    async def display_stats():
        while True:
            await asyncio.sleep(300)  # 5 minutes
            print(stats.get_summary())
    
    monitor_tasks.append(display_stats())
    
    await asyncio.gather(*monitor_tasks)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n\nMonitoring stopped by user")
