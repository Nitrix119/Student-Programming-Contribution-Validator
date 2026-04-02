import re

from ollama import chat

from pathlib import Path

class OllamaClassifier:
    """LLM inference client for journal claim extraction and commit validation.

    Wraps the Ollama chat API and manages the prompt templates for all three
    processing stages: journal claim extraction, commit validation, and self-refine.
    Prompts are loaded from files under artificial_data/prompting/ at initialisation.
    Structured output is delimited by %BEGIN%/%END% markers in the LLM's response.

    Args:
        model: Ollama model identifier to use for inference. Defaults to
            'llama3.1:8b-instruct-q8_0', which is significantly underpowered for
            production use — a larger model is strongly recommended.
    """

    def __init__(self, model='llama3.1:8b-instruct-q8_0'):
        self.start_delimiter = '%BEGIN%'
        self.end_delimiter = '%END%'
        self.class_pattern = rf'{self.start_delimiter}\s*(.*?)\s*{self.end_delimiter}'
        self.model = model

        prompt_path = Path(__file__).parent.parent.parent / "artificial_data" / "prompting" / "ollama_journal_processing_system_prompt_v2"
        with open(prompt_path, "r") as f:
            self.journal_system_prompt = self.replace_delimiters(f.read())

        prompt_path = Path(__file__).parent.parent.parent / "artificial_data" / "prompting" / "ollama_commit_processing_prompt_v2"
        with open(prompt_path, "r") as f:
            self.commit_system_prompt = self.replace_delimiters(f.read())

        prompt_path = Path(__file__).parent.parent.parent / "artificial_data" / "prompting" / "ollama_self_refine_critic_system_prompt"
        with open(prompt_path, "r") as f:
            self.self_refine_critic_system_prompt = self.replace_delimiters(f.read())

        prompt_path = Path(__file__).parent.parent.parent / "artificial_data" / "prompting" / "ollama_self_refine_critic_prompt"
        with open(prompt_path, "r") as f:
            self.self_refine_critic_prompt = self.replace_delimiters(f.read())

        prompt_path = Path(__file__).parent.parent.parent / "artificial_data" / "prompting" / "ollama_self_refine_refinement_system_prompt"
        with open(prompt_path, "r") as f:
            self.self_refine_critic_refinement_system_prompt = self.replace_delimiters(f.read())

        prompt_path = Path(__file__).parent.parent.parent / "artificial_data" / "prompting" / "ollama_self_refine_refinement_prompt"
        with open(prompt_path, "r") as f:
            self.self_refine_critic_refinement_prompt = self.replace_delimiters(f.read())

    def replace_delimiters(self, text):
        return text.replace('<START>', self.start_delimiter).replace('<END>', self.end_delimiter)

    def prompt_model_for_journal(self, journal_contents, prompt_replacements=None):
        """Extract discrete claims from a student's journal text.

        Sends the journal contents to the model with the journal system prompt.
        Attempts to extract the structured claim list from between %BEGIN%/%END%
        delimiters in the response.

        Args:
            journal_contents: Raw journal text (or pre-processed claims string).
            prompt_replacements: Optional dict of placeholder substitutions to apply
                to the system prompt before sending.

        Returns:
            Tuple of (full_response: str, delimited_claims: str | None). The second
            element is None if the model's response did not contain the expected delimiters.
        """
        prompt = self.journal_system_prompt

        if prompt_replacements is not None:
            for k, v in prompt_replacements.items():
                prompt = prompt.replace(k, v)

        conversation = [
            {'role': 'system', 'content': prompt},
            {'role': 'user', 'content': journal_contents},
        ]

        reply = chat(model=self.model, messages=conversation, options={'num_predict': 2500, 'keep_alive': 0})

        response_str = reply.message.content
        between_delimiters = None
        pattern = rf"{self.start_delimiter}(.*?){self.end_delimiter}"
        match = re.search(pattern, response_str, re.DOTALL)
        if match:
            between_delimiters = match.group(1).strip()

        return reply.message.content, between_delimiters

    def prompt_model_for_commit(self, prompt_replacements, self_refine_iterations=0, output_prompt=False):
        """Validate extracted claims against commit evidence.

        Sends the commit summary and extracted claims to the model using the commit
        validation prompt. The prompt template uses <DATA> and <CLASSES> as placeholders
        for the commit summary and claims respectively.

        Args:
            prompt_replacements: Dict of placeholder substitutions, typically
                {'<DATA>': commit_summary, '<CLASSES>': journal_claims}.
            self_refine_iterations: Unused parameter — self-refine is handled separately
                by perform_self_refine().
            output_prompt: If True, the constructed prompt string is included in the
                return value (useful for logging/debugging).

        Returns:
            If output_prompt is False: (response: str, delimited_validations: str | None).
            If output_prompt is True: (prompt: str, response: str, delimited_validations: str | None).
        """
        prompt = self.commit_system_prompt

        if prompt_replacements is not None:
            for k, v in prompt_replacements.items():
                prompt = prompt.replace(k, v)

        conversation = [
            {'role': 'user', 'content': prompt},
        ]

        reply = chat(model=self.model, messages=conversation, options={'num_predict': 2500, 'keep_alive': 0})

        response_str = reply.message.content
        between_delimiters = None
        pattern = rf"{self.start_delimiter}(.*?){self.end_delimiter}"
        match = re.search(pattern, response_str, re.DOTALL)
        if match:
            between_delimiters = match.group(1).strip()

        if output_prompt:
            return prompt, response_str, between_delimiters
        else:
            return response_str, between_delimiters

    def perform_self_refine(self, draft, prompt_replacements):
        """Run one critic/refinement pass over an initial commit validation draft.

        Implements a two-step self-refine loop:
        1. Critic step — the model critiques the initial draft against the same
           commit and claims context.
        2. Refinement step — the model produces a revised validation using the
           critic's feedback.

        Args:
            draft: The initial commit validation response to be refined.
            prompt_replacements: The same placeholder dict used for the original
                commit prompt (provides context to both the critic and refinement steps).

        Returns:
            Tuple of (critic_response: str, refined_response: str,
            delimited_refined_validations: str | None).
        """
        critic_prompt = self.self_refine_critic_prompt
        refinement_prompt = self.self_refine_critic_refinement_prompt

        if prompt_replacements is not None:
            for k, v in prompt_replacements.items():
                critic_prompt = critic_prompt.replace(k, v)
                refinement_prompt = refinement_prompt.replace(k, v)

        # Critic Step
        critic_prompt = critic_prompt.replace('<INITIAL_DRAFT>', draft)
        critic_conversation = [
            {'role': 'system', 'content': self.self_refine_critic_system_prompt},
            {'role': 'user', 'content': critic_prompt},
        ]
        critic_reply = chat(model=self.model, messages=critic_conversation, options={'num_predict': 2500, 'keep_alive': 0})
        critic_reply_str = critic_reply.message.content

        # Refinement Step
        refinement_prompt = refinement_prompt.replace('<CRITIC_OUTPUT>', critic_reply_str)
        refinement_conversation = [
            {'role': 'system', 'content': self.self_refine_critic_refinement_system_prompt},
            {'role': 'user', 'content': refinement_prompt},
        ]
        refinement_reply = chat(model=self.model, messages=refinement_conversation, options={'num_predict': 2500, 'keep_alive': 0})
        refinement_reply_str = refinement_reply.message.content

        between_delimiters = None
        pattern = rf"{self.start_delimiter}(.*?){self.end_delimiter}"
        match = re.search(pattern, refinement_reply_str, re.DOTALL)
        if match:
            between_delimiters = match.group(1).strip()

        return critic_reply_str, refinement_reply_str, between_delimiters


if __name__ == '__main__':
    classifier = OllamaClassifier()
    print(classifier.self_refine_critic_prompt)