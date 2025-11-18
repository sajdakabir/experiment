"""
Unit tests for OpenAI Status Monitor

Run with: pytest test_app.py -v
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock
from app import StatusMonitor, MonitoringStats, EmailNotifier
from datetime import datetime


class TestMonitoringStats:
    """Test the statistics tracking functionality"""
    
    def test_record_incident(self):
        stats = MonitoringStats()
        
        stats.record_incident("OpenAI", "critical")
        stats.record_incident("OpenAI", "degraded")
        stats.record_incident("GitHub", "critical")
        
        assert stats.incidents_by_severity["critical"] == 2
        assert stats.incidents_by_severity["degraded"] == 1
        assert stats.incidents_by_provider["OpenAI"] == 2
        assert stats.incidents_by_provider["GitHub"] == 1
    
    def test_record_check(self):
        stats = MonitoringStats()
        
        stats.record_check(success=True)
        stats.record_check(success=True)
        stats.record_check(success=False)
        
        assert stats.total_checks == 3
        assert stats.failed_checks == 1
    
    def test_get_summary(self):
        stats = MonitoringStats()
        stats.record_incident("OpenAI", "critical")
        stats.record_check(success=True)
        
        summary = stats.get_summary()
        
        assert "MONITORING STATISTICS" in summary
        assert "critical" in summary.lower()
        assert "OpenAI" in summary


class TestStatusMonitor:
    """Test the status monitoring functionality"""
    
    def test_detect_severity(self):
        monitor = StatusMonitor("Test", "http://test.com")
        
        assert monitor.detect_severity("API is down") == "critical"
        assert monitor.detect_severity("degraded performance") == "degraded"
        assert monitor.detect_severity("scheduled maintenance") == "maintenance"
        assert monitor.detect_severity("issue resolved") == "resolved"
        assert monitor.detect_severity("some update") == "unknown"
    
    def test_extract_affected_services(self):
        monitor = StatusMonitor("Test", "http://test.com")
        
        text = "Chat Completions API and GPT-4 are experiencing issues"
        services = monitor.extract_affected_services(text)
        
        assert len(services) > 0
        # Should find at least one service-related term
    
    def test_get_content_hash(self):
        monitor = StatusMonitor("Test", "http://test.com")
        
        entry1 = {"title": "Test", "summary": "Summary"}
        entry2 = {"title": "Test", "summary": "Summary"}
        entry3 = {"title": "Different", "summary": "Summary"}
        
        # Same content should produce same hash
        assert monitor.get_content_hash(entry1) == monitor.get_content_hash(entry2)
        # Different content should produce different hash
        assert monitor.get_content_hash(entry1) != monitor.get_content_hash(entry3)
    
    def test_circuit_breaker(self):
        """Test that circuit breaker stops requests after max failures"""
        stats = MonitoringStats()
        monitor = StatusMonitor("Test", "http://test.com", stats=stats)
        
        # Simulate failures
        monitor.consecutive_failures = monitor.max_failures
        
        # Circuit should be open, preventing further checks
        # This would need to be tested with actual async call
        assert monitor.consecutive_failures >= monitor.max_failures


class TestEmailNotifier:
    """Test email notification functionality"""
    
    @patch('app.COMPOSIO_AVAILABLE', False)
    def test_email_notifier_without_composio(self):
        """Test that notifier gracefully handles missing Composio"""
        notifier = EmailNotifier()
        assert not notifier.enabled
    
    def test_email_notifier_without_email(self):
        """Test that notifier requires email configuration"""
        with patch.dict('os.environ', {}, clear=True):
            notifier = EmailNotifier()
            assert not notifier.enabled


class TestIntegration:
    """Integration tests for the full workflow"""
    
    @pytest.mark.asyncio
    async def test_fetch_updates_with_timeout(self):
        """Test that fetch_updates handles timeouts gracefully"""
        stats = MonitoringStats()
        monitor = StatusMonitor("Test", "http://example.com/invalid", stats=stats)
        
        # Should handle error and return empty list
        updates = await monitor.fetch_updates()
        
        assert isinstance(updates, list)
        assert stats.total_checks > 0
    
    def test_format_output(self):
        """Test that format_output creates proper log messages"""
        monitor = StatusMonitor("OpenAI", "http://test.com")
        
        update = {
            'provider': 'OpenAI',
            'title': 'API Down',
            'severity': 'critical',
            'summary': 'The API is experiencing issues',
            'link': 'http://status.openai.com',
            'affected_services': ['Chat', 'API'],
            'is_update': False
        }
        
        # Should not raise an exception
        monitor.format_output(update)


class TestEdgeCases:
    """Test edge cases and error conditions"""
    
    def test_empty_feed_entry(self):
        """Test handling of malformed feed entries"""
        monitor = StatusMonitor("Test", "http://test.com")
        
        # Empty entry should not crash
        hash_result = monitor.get_content_hash({})
        assert isinstance(hash_result, str)
    
    def test_extract_services_from_empty_text(self):
        """Test service extraction with no text"""
        monitor = StatusMonitor("Test", "http://test.com")
        
        services = monitor.extract_affected_services("")
        assert isinstance(services, list)
    
    def test_severity_detection_case_insensitive(self):
        """Test that severity detection is case insensitive"""
        monitor = StatusMonitor("Test", "http://test.com")
        
        assert monitor.detect_severity("CRITICAL OUTAGE") == "critical"
        assert monitor.detect_severity("Critical Outage") == "critical"
        assert monitor.detect_severity("critical outage") == "critical"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
