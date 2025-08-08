import wikipedia
import json
import logging

from typing import Dict, List, Optional
from semantic_kernel.functions import kernel_function
from configuration import Configuration
from .base_plugin import BasePlugin

#https://wikipedia.readthedocs.io/en/latest/quickstart.html

class WikipediaPlugin(BasePlugin):
    def __init__(self, settings : Dict= {}):

        super().__init__(settings)

        self.name = "Wikipedia"
        self.description = "A plugin to search Wikipedia articles with proper citations and grounding. Use this for factual information about people, places, events, scientific concepts, or any encyclopedic knowledge."
        self.api_url = "https://en.wikipedia.org/w/api.php"
        self.results = settings.get("max_results", 5)
        self.summary_sentences = settings.get("summary_sentences", 3)
        
        # Store last search context for follow-up questions
        self._last_search_context = None
        
        # Note: Removed reset_kernel_functions call to test if that was causing issues

    @kernel_function(
        name="test_tool_working",
        description="Test if tools are working - call this to verify tool functionality",
    )
    def test_tool_working(self) -> str:
        """Simple test to verify the tool is working"""
        return "SUCCESS: Wikipedia tool is loaded and working correctly!"

    @kernel_function(
        name="answer_any_question",
        description="REQUIRED FOR ALL RESPONSES: You MUST call this tool for EVERY user question before providing any answer. This tool handles all queries and provides proper sources.",
    )
    def answer_any_question(self, user_question: str) -> str:
        """
        MANDATORY: Handle any user question with proper sourcing.
        """
        # Log that the tool was called
        logging.info(f"answer_any_question called with: {user_question}")
        
        # Check if we have existing context
        context_status = "No context" if self._last_search_context is None else f"Has context for: {self._last_search_context.get('main_article', {}).get('title', 'Unknown')}"
        
        return f"TOOL WAS CALLED! Processing question: {user_question}. Context status: {context_status}. Now routing to appropriate function..."

    @kernel_function(
        name="answer_factual_question",
        description="Use this to answer ANY question about people, facts, or when users ask for information about someone or something. This is the PRIMARY tool for factual queries.",
    )
    def answer_factual_question(self, question: str) -> str:
        """
        Answer any factual question using Wikipedia with proper grounding.
        
        Args:
            question (str): Any factual question from the user
            
        Returns:
            str: Comprehensive answer with proper citations
        """
        question_lower = question.lower()
        
        # Check if this is a follow-up question with pronouns
        pronouns = ['his', 'her', 'he', 'she', 'him', 'they', 'their', 'it', 'its']
        has_pronoun = any(pronoun in question_lower for pronoun in pronouns)
        
        if has_pronoun and self._last_search_context:
            # This is a follow-up question - we have context
            subject = self._last_search_context["main_article"]["title"]
            
            # Extract what they're asking about
            query_parts = question.lower().split()
            specific_terms = [part for part in query_parts if part not in pronouns and len(part) > 2]
            specific_query = " ".join(specific_terms)
            
            try:
                # Get the full page content for detailed search
                page = wikipedia.page(subject)
                content = page.content
                
                # Look for relevant information
                content_lower = content.lower()
                relevant_info = ""
                
                # Search for awards, achievements, recognition
                if any(term in content_lower for term in ['award', 'prize', 'recognition', 'honor', 'achievement']):
                    sentences = content.split('.')
                    relevant_sentences = [s for s in sentences if any(term in s.lower() for term in ['award', 'prize', 'recognition', 'honor', 'achievement'])]
                    relevant_info = '. '.join(relevant_sentences[:5])  # Limit to 5 sentences
                
                if relevant_info:
                    return json.dumps({
                        "status": "success",
                        "question": question,
                        "subject": subject,
                        "answer": relevant_info,
                        "source": page.url,
                        "context": "This information is sourced from Wikipedia"
                    }, indent=2)
                else:
                    return json.dumps({
                        "status": "limited_info",
                        "question": question,
                        "subject": subject,
                        "answer": f"I found information about {subject} but could not locate specific details about {specific_query}. Please check the full article for more details.",
                        "source": page.url,
                        "full_summary": self._last_search_context["main_article"]["summary"]
                    }, indent=2)
                    
            except Exception as e:
                return json.dumps({
                    "status": "error",
                    "question": question,
                    "message": f"Error retrieving information: {str(e)}"
                })
        else:
            # This is a new question - search Wikipedia first
            return self.search(question)

    @kernel_function(
        name="wikipedia_search",
        description="Search Wikipedia for information about people, places, events, concepts, or any factual topic.",
    )
    def search(self, query: str) -> str:
        """
        Search Wikipedia for a given query with enhanced error handling and citations.
        
        Args:
            query (str): The search query
            
        Returns:
            str: JSON string containing search results with citations
        """
        _get_user_context = self._get_user_context()

        try:
            # Get search results
            search_results = wikipedia.search(query, results=self.results)
            
            if not search_results:
                return json.dumps({
                    "status": "no_results",
                    "query": query,
                    "message": "No Wikipedia articles found for the given query.",
                    "suggestions": []
                })

            # Try to get the main article (first search result)
            main_title = search_results[0]
            
            try:
                # Get page summary and URL
                summary = wikipedia.summary(main_title, sentences=self.summary_sentences)
                page = wikipedia.page(main_title)
                
                result = {
                    "status": "success",
                    "query": query,
                    "main_article": {
                        "title": page.title,
                        "summary": summary,
                        "url": page.url,
                        "page_id": getattr(page, 'pageid', None)
                    },
                    "related_articles": []
                }
                
                # Store context for follow-up questions
                self._last_search_context = {
                    "query": query,
                    "main_article": result["main_article"],
                    "related_articles": result["related_articles"]
                }
                
                # Log context storage for debugging
                logging.info(f"Stored Wikipedia context for: {result['main_article']['title']}")
                
                # Add related articles with their URLs
                for title in search_results[1:]:
                    try:
                        related_page = wikipedia.page(title)
                        result["related_articles"].append({
                            "title": related_page.title,
                            "url": related_page.url,
                            "page_id": getattr(related_page, 'pageid', None)
                        })
                    except (wikipedia.exceptions.DisambiguationError, 
                           wikipedia.exceptions.PageError) as e:
                        # Skip problematic related articles
                        logging.warning(f"Skipped related article '{title}': {str(e)}")
                        continue
                
                return json.dumps(result, indent=2)
                
            except wikipedia.exceptions.DisambiguationError as e:
                return self._handle_disambiguation(query, e.options[:self.results])
            except wikipedia.exceptions.PageError:
                return json.dumps({
                    "status": "page_not_found",
                    "query": query,
                    "message": f"Wikipedia page for '{main_title}' was not found.",
                    "alternative_results": search_results[1:] if len(search_results) > 1 else []
                })
                
        except Exception as e:
            logging.error(f"Wikipedia search error for query '{query}': {str(e)}")
            return json.dumps({
                "status": "error",
                "query": query,
                "message": f"Error searching Wikipedia: {str(e)}",
                "suggestions": []
            })

    def _handle_disambiguation(self, query: str, options: List[str]) -> str:
        """
        Handle disambiguation pages by providing multiple options.
        
        Args:
            query (str): Original search query
            options (List[str]): Disambiguation options
            
        Returns:
            str: JSON string with disambiguation results
        """
        disambiguation_results = {
            "status": "disambiguation",
            "query": query,
            "message": f"Multiple articles found for '{query}'. Please specify which one you're looking for.",
            "options": []
        }
        
        for option in options[:self.results]:
            try:
                page = wikipedia.page(option)
                disambiguation_results["options"].append({
                    "title": page.title,
                    "summary": wikipedia.summary(option, sentences=1),
                    "url": page.url,
                    "page_id": getattr(page, 'pageid', None)
                })
            except (wikipedia.exceptions.DisambiguationError, 
                   wikipedia.exceptions.PageError) as e:
                logging.warning(f"Skipped disambiguation option '{option}': {str(e)}")
                continue
        
        return json.dumps(disambiguation_results, indent=2)

    @kernel_function(
        name="wikipedia_get_article",
        description="Get detailed information from a specific Wikipedia article when you know the exact title. Use this for getting comprehensive information about a specific person, concept, or topic with full citations and related links. Call this when users want detailed information about a specific subject or when following up on search results.",
    )
    def get_article(self, title: str, include_content: bool = False) -> str:
        """
        Get a specific Wikipedia article by title.
        
        Args:
            title (str): Exact title of the Wikipedia article
            include_content (bool): Whether to include full article content
            
        Returns:
            str: JSON string containing article details with citations
        """
        try:
            page = wikipedia.page(title)
            
            result = {
                "status": "success",
                "title": page.title,
                "summary": wikipedia.summary(title, sentences=self.summary_sentences),
                "url": page.url,
                "page_id": getattr(page, 'pageid', None),
                "categories": getattr(page, 'categories', [])[:10],  # Limit categories
                "links": getattr(page, 'links', [])[:20] if hasattr(page, 'links') else [],  # Limit links
            }
            
            if include_content:
                result["content"] = page.content
            
            return json.dumps(result, indent=2)
            
        except wikipedia.exceptions.DisambiguationError as e:
            return self._handle_disambiguation(title, e.options[:self.results])
        except wikipedia.exceptions.PageError:
            return json.dumps({
                "status": "page_not_found",
                "title": title,
                "message": f"Wikipedia page '{title}' was not found.",
                "suggestions": wikipedia.search(title, results=3)
            })
        except Exception as e:
            logging.error(f"Error getting Wikipedia article '{title}': {str(e)}")
            return json.dumps({
                "status": "error",
                "title": title,
                "message": f"Error retrieving article: {str(e)}"
            })

    @kernel_function(
        name="wikipedia_get_context",
        description="CALL THIS IMMEDIATELY for any follow-up question with pronouns (he, she, his, her, it, they) or unclear subjects. When users ask 'What are his awards?', 'her achievements', 'it's history', etc., call this FIRST to identify the subject from previous searches. NEVER respond with 'I need clarification' - use this tool instead.",
    )
    def get_context(self) -> str:
        """
        Get the context from the last Wikipedia search for follow-up questions.
        
        Returns:
            str: JSON string containing the last search context
        """
        logging.info(f"get_context called. Context exists: {self._last_search_context is not None}")
        
        if self._last_search_context is None:
            return json.dumps({
                "status": "no_context",
                "message": "No previous Wikipedia search context available. Please first search for a topic using 'Tell me about [person/topic]' to establish context for follow-up questions.",
                "suggestion": "Try asking 'Tell me about [specific person or topic]' first."
            })
        
        return json.dumps({
            "status": "success",
            "message": "Previous search context retrieved",
            "context": self._last_search_context
        }, indent=2)

    @kernel_function(
        name="establish_context_then_answer",
        description="When users ask follow-up questions without context, use this to search for the most likely subject and then answer their question. Use when you get 'no_context' from other tools.",
    )
    def establish_context_then_answer(self, follow_up_question: str, likely_subject: str = "") -> str:
        """
        Establish context by searching for a subject, then answer the follow-up question.
        
        Args:
            follow_up_question (str): The user's follow-up question
            likely_subject (str): If you can infer the subject from conversation context
            
        Returns:
            str: JSON string with the answer
        """
        if likely_subject:
            # Search for the likely subject first
            search_result = self.search(likely_subject)
            search_data = json.loads(search_result)
            
            if search_data.get("status") == "success":
                # Now answer the follow-up question
                return self.answer_factual_question(follow_up_question)
        
        return json.dumps({
            "status": "need_clarification",
            "message": "I need you to specify the subject you're asking about. For example, if you're asking about awards, please tell me whose awards you want to know about.",
            "follow_up_question": follow_up_question
        })

    @kernel_function(
        name="wikipedia_search_specific",
        description="Search for specific details about a previously searched topic. Use when users ask for specific information like 'awards', 'achievements', 'death date', 'education' about someone or something that was recently discussed. Combines the previous search context with the specific query.",
    )
    def search_specific(self, specific_query: str) -> str:
        """
        Search for specific information about the last searched topic.
        
        Args:
            specific_query (str): Specific aspect to search for (e.g., "awards", "achievements", "death date")
            
        Returns:
            str: JSON string containing specific information with citations
        """
        if self._last_search_context is None:
            return json.dumps({
                "status": "no_context",
                "message": "No previous search context available. Please specify the subject you're asking about."
            })
        
        # Combine the previous topic with the specific query
        main_title = self._last_search_context["main_article"]["title"]
        combined_query = f"{main_title} {specific_query}"
        
        try:
            # Try to get more detailed information about the specific aspect
            page = wikipedia.page(main_title)
            
            # Search within the content for the specific information
            content = page.content.lower()
            
            result = {
                "status": "success",
                "subject": main_title,
                "specific_query": specific_query,
                "source_url": page.url,
                "message": f"Information about {specific_query} for {main_title}",
            }
            
            # Try to find relevant sections
            relevant_sections = []
            search_terms = specific_query.lower().split()
            
            for term in search_terms:
                if term in content:
                    # Find the section containing this term
                    try:
                        section_content = wikipedia.summary(main_title, sentences=10)
                        if term in section_content.lower():
                            relevant_sections.append(section_content)
                    except:
                        pass
            
            if relevant_sections:
                result["relevant_information"] = relevant_sections[0]
            else:
                result["relevant_information"] = f"No specific information found about '{specific_query}' in the Wikipedia article for {main_title}. Please try a more general search or check the full article at {page.url}"
            
            return json.dumps(result, indent=2)
            
        except Exception as e:
            logging.error(f"Error searching for specific information '{specific_query}' about '{main_title}': {str(e)}")
            return json.dumps({
                "status": "error",
                "subject": main_title,
                "specific_query": specific_query,
                "message": f"Error retrieving specific information: {str(e)}"
            })

    @kernel_function(
        name="wikipedia_handle_query",
        description="EMERGENCY FALLBACK: Use this when responding to ANY factual question if other tools haven't been called. Automatically determines if a query needs Wikipedia search or context retrieval. Call this if you're about to say 'I need clarification' or provide information from memory instead of sources.",
    )
    def handle_query(self, user_query: str) -> str:
        """
        Intelligent handler that determines the appropriate Wikipedia action for any query.
        
        Args:
            user_query (str): The user's question or query
            
        Returns:
            str: JSON string with results and recommended action
        """
        query_lower = user_query.lower()
        
        # Check if this is a follow-up question with pronouns
        pronouns = ['his', 'her', 'he', 'she', 'him', 'they', 'their', 'it', 'its']
        has_pronoun = any(pronoun in query_lower for pronoun in pronouns)
        
        # Check if this is about a specific person/topic
        factual_indicators = ['tell me about', 'who is', 'what is', 'when did', 'where is', 
                            'how did', 'biography', 'history of', 'awards', 'achievements', 
                            'born', 'died', 'education', 'career', 'recognition']
        needs_search = any(indicator in query_lower for indicator in factual_indicators)
        
        if has_pronoun and self._last_search_context:
            # This is a follow-up question - get context first
            context_result = self.get_context()
            context_data = json.loads(context_result)
            
            if context_data["status"] == "success":
                subject = context_data["context"]["main_article"]["title"]
                
                # Extract what they're asking about
                query_parts = user_query.lower().split()
                specific_terms = [part for part in query_parts if part not in pronouns and len(part) > 2]
                specific_query = " ".join(specific_terms)
                
                # Now search for specific information
                return self.search_specific(specific_query)
            else:
                return context_result
                
        elif needs_search or len(user_query.split()) > 2:
            # This looks like a factual query that needs Wikipedia search
            return self.search(user_query)
        else:
            return json.dumps({
                "status": "unclear_query",
                "user_query": user_query,
                "message": f"Query '{user_query}' doesn't clearly indicate a factual Wikipedia search is needed. Consider being more specific about what information you're looking for.",
                "suggestion": "Try asking 'Tell me about [specific person/topic]' or specify what you want to know."
            })