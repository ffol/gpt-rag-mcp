#!/usr/bin/env python3
"""
Test script to verify Wikipedia tool is working correctly
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from tools.wikipedia import WikipediaPlugin
from configuration import Configuration

def test_wikipedia_plugin():
    """Test the Wikipedia plugin directly"""
    print("Testing Wikipedia Plugin...")
    
    # Create a mock configuration
    config = Configuration()
    
    # Initialize the plugin
    settings = {
        "config": config,
        "max_results": 3,
        "summary_sentences": 2
    }
    
    plugin = WikipediaPlugin(settings)
    
    # Test basic search
    print("\n1. Testing basic search...")
    result = plugin.search("Leonhard Euler")
    print(f"Search result: {result[:200]}...")
    
    # Test context retrieval
    print("\n2. Testing context retrieval...")
    context_result = plugin.get_context()
    print(f"Context result: {context_result[:200]}...")
    
    # Test specific search
    print("\n3. Testing specific search...")
    specific_result = plugin.search_specific("awards achievements")
    print(f"Specific result: {specific_result[:200]}...")
    
    # Test handle query
    print("\n4. Testing handle query...")
    handle_result = plugin.handle_query("Can you summarize what are his awards or recognitions?")
    print(f"Handle result: {handle_result[:200]}...")

if __name__ == "__main__":
    test_wikipedia_plugin()
