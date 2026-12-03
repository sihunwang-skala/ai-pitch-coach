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
import org.hibernate.annotations.ColumnDefault;
import org.hibernate.annotations.DynamicUpdate;

// 사용자 (표는 V4__users.sql). 한 이메일에 계정 하나, 간편 로그인은 UserSocialAccount로 연결
// DynamicUpdate: 바뀐 칸만 UPDATE (이름만 바꿨는데 비밀번호·쿠키 판까지 예전 값으로 다시 쓰지 않게, #371 리뷰). 차례는 AccountService가 줄 잠금으로 지킴
@DynamicUpdate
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

    // 이메일 주인이 확인됐는지. 이메일 가입은 확인 절차가 없어 false, 확인된 간편 로그인으로 만든 계정만 true.
    // 같은 이메일 간편 로그인은 이 값과 서비스 쪽 확인이 둘 다 true일 때만 연결 (남이 먼저 가입해 둔 계정에 들어가지 않게, #204 리뷰)
    @Column(nullable = false)
    private boolean emailVerified;

    // 로그인 쿠키의 판 (V14). 쿠키의 ver와 다르면 로그인 안 한 것으로 봄 — 비밀번호를 바꾸면 +1이라 다른 기기의 쿠키가 끝남 (#371 리뷰)
    @ColumnDefault("0") // V14와 같게 (예전 ddl-auto: update로 만든 DB도 같은 모양)
    @Column(nullable = false)
    private int tokenVersion;

    private User(String email, String name, String passwordHash, boolean emailVerified) {
        this.email = email;
        this.name = name;
        this.passwordHash = passwordHash;
        this.emailVerified = emailVerified;
    }

    public static User withPassword(String email, String name, String passwordHash) {
        return new User(email, name, passwordHash, false);
    }

    public static User social(String email, String name, boolean emailVerified) {
        return new User(email, name, null, emailVerified);
    }

    // 계정 설정 (AccountService)
    public void changeName(String name) {
        this.name = name;
    }

    // 비밀번호를 바꾸면 그전에 발급한 로그인 쿠키를 모두 끝냄 (바꾼 기기에는 컨트롤러가 새 판으로 다시 줌)
    public void changePassword(String passwordHash) {
        this.passwordHash = passwordHash;
        this.tokenVersion++;
    }
}
