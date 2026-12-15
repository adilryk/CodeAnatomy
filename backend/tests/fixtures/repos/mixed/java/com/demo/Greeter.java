package com.demo;

import com.demo.util.Strings;

/** Greets people. */
public class Greeter extends BaseGreeter {
    /** Build a greeting. */
    public String greet(String name) {
        return prefix() + Strings.capitalize(name);
    }

    private String prefix() {
        return "Hello, ";
    }
}

class BaseGreeter {}
