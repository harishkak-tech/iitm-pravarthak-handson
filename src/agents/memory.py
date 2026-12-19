"""One local CLI session. Retain a scheme identifier, never the user transcript."""
import re
import time


class Memory:
    def __init__(self, ttl=900, clock=time.monotonic):
        self.clock, self.ttl = clock, ttl
        self.clear()

    def clear(self):
        self.topic, self.expires = "", 0

    def remember(self, question):
        match = re.search(r"\b(?:PM-?[A-Z]{2,12}(?:-[UG])?|ADIP|AMRUT|CPGRAMS)\b", question.upper())
        if match:
            self.topic = match.group()
            self.expires = self.clock() + self.ttl

    def resolve(self, question):
        if self.clock() >= self.expires:
            self.clear()
        if self.topic:
            return re.sub(r"\b(it|this scheme|that scheme)\b", self.topic, question, flags=re.I)
        return question
