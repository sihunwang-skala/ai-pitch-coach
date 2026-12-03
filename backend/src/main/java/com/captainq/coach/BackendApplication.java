package com.captainq.coach;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

import java.util.TimeZone;

@SpringBootApplication
public class BackendApplication {

    public static void main(String[] args) {
        if (args.length > 0 && "--document-worker".equals(args[0])) {
            System.exit(com.captainq.coach.document.DocumentWorker.execute(args));
        }
        TimeZone.setDefault(TimeZone.getTimeZone("Asia/Seoul")); // before Spring starts
        SpringApplication.run(BackendApplication.class, args);
    }

}
