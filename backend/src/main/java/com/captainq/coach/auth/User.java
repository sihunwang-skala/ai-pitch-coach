package com.captainq.coach.auth;

import com.captainq.coach.global.entity.BaseTimeEntity;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

// 사용자 (표는 V4__users.sql). 한 이메일에 계정 하나, 간편 로그인은 UserSocialAccount로 연결
@Entity
@Table(name = "users")
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class User extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, unique = true, length = 320)
    private String email;

    @Column(nullable = false, length = 100)
    private String name;

    // BCrypt. 간편 로그인으로만 가입했으면 null → 이메일 로그인은 안 됨
    @Column(length = 100)
    private String passwordHash;

    private User(String email, String name, String passwordHash) {
        this.email = email;
        this.name = name;
        this.passwordHash = passwordHash;
    }

    public static User withPassword(String email, String name, String passwordHash) {
        return new User(email, name, passwordHash);
    }

    public static User social(String email, String name) {
        return new User(email, name, null);
    }
}
